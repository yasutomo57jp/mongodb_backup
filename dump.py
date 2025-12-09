#!/usr/bin/env python3
"""MongoDB Database Backup Tool

This script backs up a MongoDB database to a compressed JSON format.
Large collections are automatically split into chunks to avoid memory issues.
"""

import argparse
import json
import sys
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

from pymongo import MongoClient
from pymongo.errors import ConnectionFailure, ServerSelectionTimeoutError


# Configuration
BATCH_SIZE = 1000  # Number of documents per batch
MAX_DOCS_PER_FILE = 10000  # Maximum documents per JSON file (for splitting large collections)


def parse_args() -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="Backup MongoDB database to compressed JSON format"
    )
    parser.add_argument(
        "uri",
        help="MongoDB connection URI (e.g., mongodb://localhost:27017)",
    )
    parser.add_argument(
        "output",
        help="Output file path (e.g., backup.zip)",
    )
    parser.add_argument(
        "--database",
        "-d",
        help="Database name to backup (if not specified in URI)",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=BATCH_SIZE,
        help=f"Number of documents to process at once (default: {BATCH_SIZE})",
    )
    parser.add_argument(
        "--max-docs-per-file",
        type=int,
        default=MAX_DOCS_PER_FILE,
        help=f"Maximum documents per file for large collections (default: {MAX_DOCS_PER_FILE})",
    )
    return parser.parse_args()


def get_database_name(client: MongoClient, uri: str, db_arg: str | None) -> str | List[str]:
    """Extract database name from URI or argument. Returns 'all' for all databases."""
    if db_arg:
        return db_arg

    # Try to extract from URI
    if "/" in uri:
        parts = uri.split("/")
        if len(parts) > 3 and parts[3]:
            db_name = parts[3].split("?")[0]
            if db_name:
                return db_name

    # List available databases
    databases = client.list_database_names()
    # Filter out system databases
    user_databases = [db for db in databases if db not in ["admin", "local", "config"]]

    if not user_databases:
        print("Error: No user databases found.", file=sys.stderr)
        sys.exit(1)

    print("Available databases:")
    for idx, db in enumerate(user_databases, 1):
        print(f"  {idx}. {db}")
    print("  all. All databases")

    choice = input("Select database number (or 'all'): ").strip().lower()

    # Handle 'all' selection
    if choice == "all":
        return user_databases

    try:
        idx = int(choice) - 1
        if 0 <= idx < len(user_databases):
            return user_databases[idx]
    except ValueError:
        pass

    print("Error: Invalid selection.", file=sys.stderr)
    sys.exit(1)


def json_serializer(obj: Any) -> Any:
    """Custom JSON serializer for MongoDB objects."""
    from bson import ObjectId
    from datetime import datetime

    if isinstance(obj, ObjectId):
        return str(obj)
    elif isinstance(obj, datetime):
        return obj.isoformat()
    elif isinstance(obj, bytes):
        return obj.decode("utf-8", errors="ignore")
    raise TypeError(f"Object of type {type(obj)} is not JSON serializable")


def backup_collection(
    collection,
    zip_file: zipfile.ZipFile,
    collection_name: str,
    batch_size: int,
    max_docs_per_file: int,
) -> None:
    """Backup a single collection with batch processing and file splitting."""
    print(f"  Backing up collection: {collection_name}")

    total_docs = collection.count_documents({})
    print(f"    Total documents: {total_docs:,}")

    if total_docs == 0:
        # Create empty file for empty collection
        zip_file.writestr(
            f"{collection_name}.json",
            json.dumps([], indent=2)
        )
        return

    # Calculate number of files needed
    num_files = (total_docs + max_docs_per_file - 1) // max_docs_per_file

    if num_files > 1:
        print(f"    Splitting into {num_files} files (max {max_docs_per_file:,} docs per file)")

    file_idx = 1
    doc_count_in_file = 0
    current_batch: List[Dict] = []
    processed_docs = 0

    # Process documents in batches
    cursor = collection.find({}).batch_size(batch_size)

    for doc in cursor:
        current_batch.append(doc)
        doc_count_in_file += 1
        processed_docs += 1

        # Write to file if we've reached the max docs per file
        if doc_count_in_file >= max_docs_per_file:
            filename = f"{collection_name}_part{file_idx}.json" if num_files > 1 else f"{collection_name}.json"
            zip_file.writestr(
                filename,
                json.dumps(current_batch, default=json_serializer, indent=2, ensure_ascii=False)
            )
            print(f"    Wrote {doc_count_in_file:,} documents to {filename} ({processed_docs:,}/{total_docs:,})")

            current_batch = []
            doc_count_in_file = 0
            file_idx += 1

    # Write remaining documents
    if current_batch:
        filename = f"{collection_name}_part{file_idx}.json" if num_files > 1 else f"{collection_name}.json"
        zip_file.writestr(
            filename,
            json.dumps(current_batch, default=json_serializer, indent=2, ensure_ascii=False)
        )
        print(f"    Wrote {doc_count_in_file:,} documents to {filename} ({processed_docs:,}/{total_docs:,})")

    print(f"    Completed: {processed_docs:,} documents")


def backup_database(
    uri: str,
    database_name: str,
    output_path: str,
    batch_size: int,
    max_docs_per_file: int,
) -> None:
    """Backup entire MongoDB database to a ZIP file."""
    print(f"Connecting to MongoDB: {uri}")

    try:
        client = MongoClient(uri, serverSelectionTimeoutMS=5000)
        # Test connection
        client.admin.command("ping")
        print("Connected successfully")
    except (ConnectionFailure, ServerSelectionTimeoutError) as e:
        print(f"Error: Failed to connect to MongoDB: {e}", file=sys.stderr)
        sys.exit(1)

    try:
        db = client[database_name]
        collection_names = db.list_collection_names()

        if not collection_names:
            print(f"Warning: Database '{database_name}' has no collections", file=sys.stderr)
            return

        print(f"\nBacking up database: {database_name}")
        print(f"Collections found: {len(collection_names)}")

        # Create ZIP file
        output_path_obj = Path(output_path)
        output_path_obj.parent.mkdir(parents=True, exist_ok=True)

        with zipfile.ZipFile(output_path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zip_file:
            # Add metadata
            metadata = {
                "database": database_name,
                "timestamp": datetime.now().isoformat(),
                "collections": collection_names,
                "total_collections": len(collection_names),
            }
            zip_file.writestr(
                "_metadata.json",
                json.dumps(metadata, indent=2, ensure_ascii=False)
            )

            # Backup each collection
            for collection_name in collection_names:
                collection = db[collection_name]
                backup_collection(
                    collection,
                    zip_file,
                    collection_name,
                    batch_size,
                    max_docs_per_file,
                )

        file_size = output_path_obj.stat().st_size
        file_size_mb = file_size / (1024 * 1024)
        print(f"\nBackup completed successfully!")
        print(f"Output file: {output_path}")
        print(f"File size: {file_size_mb:.2f} MB")

    finally:
        client.close()


def main():
    """Main entry point."""
    args = parse_args()

    # Connect to MongoDB
    try:
        client = MongoClient(args.uri, serverSelectionTimeoutMS=5000)
        client.admin.command("ping")

        # Get database name(s)
        database_name = get_database_name(client, args.uri, args.database)
        client.close()

        # Handle multiple databases
        if isinstance(database_name, list):
            print(f"\nBacking up {len(database_name)} databases...")
            output_path = Path(args.output)
            base_name = output_path.stem
            extension = output_path.suffix

            for idx, db_name in enumerate(database_name, 1):
                print(f"\n{'='*60}")
                print(f"Database {idx}/{len(database_name)}: {db_name}")
                print(f"{'='*60}")

                # Generate output filename for this database
                db_output = output_path.parent / f"{base_name}_{db_name}{extension}"

                backup_database(
                    args.uri,
                    db_name,
                    str(db_output),
                    args.batch_size,
                    args.max_docs_per_file,
                )

            print(f"\n{'='*60}")
            print(f"All {len(database_name)} databases backed up successfully!")
            print(f"{'='*60}")
        else:
            # Single database backup
            backup_database(
                args.uri,
                database_name,
                args.output,
                args.batch_size,
                args.max_docs_per_file,
            )

    except KeyboardInterrupt:
        print("\nBackup cancelled by user", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
