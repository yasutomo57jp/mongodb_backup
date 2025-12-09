#!/usr/bin/env python3
"""MongoDB Database Restore Tool

This script restores a MongoDB database from a compressed JSON backup created by dump.py.
"""

import argparse
import json
import sys
import zipfile
from pathlib import Path
from typing import Any, Dict, List

from pymongo import MongoClient
from pymongo.errors import ConnectionFailure, ServerSelectionTimeoutError


# Configuration
BATCH_SIZE = 1000  # Number of documents per batch insert


def parse_args() -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="Restore MongoDB database from compressed JSON backup"
    )
    parser.add_argument(
        "backup_file",
        help="Backup ZIP file path (e.g., backup.zip)",
    )
    parser.add_argument(
        "uri",
        help="MongoDB connection URI (e.g., mongodb://localhost:27017)",
    )
    parser.add_argument(
        "--database",
        "-d",
        help="Target database name (overrides the database name in backup)",
    )
    parser.add_argument(
        "--drop",
        action="store_true",
        help="Drop existing collections before restoring",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=BATCH_SIZE,
        help=f"Number of documents to insert at once (default: {BATCH_SIZE})",
    )
    return parser.parse_args()


def json_deserializer(obj: Dict[str, Any]) -> Dict[str, Any]:
    """Custom JSON deserializer for MongoDB objects."""
    from bson import ObjectId
    from datetime import datetime

    def process_value(value):
        if isinstance(value, str):
            # Try to convert ObjectId strings back to ObjectId
            if len(value) == 24:
                try:
                    return ObjectId(value)
                except:
                    pass
        elif isinstance(value, dict):
            return {k: process_value(v) for k, v in value.items()}
        elif isinstance(value, list):
            return [process_value(item) for item in value]
        return value

    return {k: process_value(v) for k, v in obj.items()}


def restore_collection(
    db,
    collection_name: str,
    documents: List[Dict],
    batch_size: int,
    drop: bool,
) -> None:
    """Restore a single collection with batch processing."""
    collection = db[collection_name]

    if drop and collection_name in db.list_collection_names():
        print(f"    Dropping existing collection: {collection_name}")
        collection.drop()

    if not documents:
        print(f"    No documents to restore for collection: {collection_name}")
        return

    total_docs = len(documents)
    print(f"    Restoring {total_docs:,} documents to collection: {collection_name}")

    # Process documents in batches
    for i in range(0, total_docs, batch_size):
        batch = documents[i:i + batch_size]
        # Deserialize ObjectIds and other special types
        batch = [json_deserializer(doc) for doc in batch]
        collection.insert_many(batch, ordered=False)

        processed = min(i + batch_size, total_docs)
        print(f"      Inserted {processed:,}/{total_docs:,} documents", end="\r")

    print(f"      Inserted {total_docs:,}/{total_docs:,} documents")
    print(f"    Completed: {collection_name}")


def restore_database(
    backup_file: str,
    uri: str,
    target_db_name: str | None,
    drop: bool,
    batch_size: int,
) -> None:
    """Restore MongoDB database from a ZIP backup file."""
    backup_path = Path(backup_file)

    if not backup_path.exists():
        print(f"Error: Backup file not found: {backup_file}", file=sys.stderr)
        sys.exit(1)

    if not backup_path.suffix == ".zip":
        print(f"Error: Backup file must be a ZIP file: {backup_file}", file=sys.stderr)
        sys.exit(1)

    print(f"Opening backup file: {backup_file}")

    try:
        with zipfile.ZipFile(backup_file, "r") as zip_file:
            # Read metadata
            if "_metadata.json" not in zip_file.namelist():
                print("Error: Invalid backup file (missing _metadata.json)", file=sys.stderr)
                sys.exit(1)

            metadata = json.loads(zip_file.read("_metadata.json"))
            source_db_name = metadata["database"]
            collections = metadata["collections"]

            print(f"Backup metadata:")
            print(f"  Source database: {source_db_name}")
            print(f"  Timestamp: {metadata.get('timestamp', 'N/A')}")
            print(f"  Collections: {len(collections)}")

            # Determine target database name
            db_name = target_db_name or source_db_name

            print(f"\nConnecting to MongoDB: {uri}")
            try:
                client = MongoClient(uri, serverSelectionTimeoutMS=5000)
                client.admin.command("ping")
                print("Connected successfully")
            except (ConnectionFailure, ServerSelectionTimeoutError) as e:
                print(f"Error: Failed to connect to MongoDB: {e}", file=sys.stderr)
                sys.exit(1)

            try:
                db = client[db_name]
                print(f"\nRestoring to database: {db_name}")

                # Group files by collection (handle multi-part files)
                collection_files: Dict[str, List[str]] = {}
                for filename in zip_file.namelist():
                    if filename == "_metadata.json":
                        continue

                    # Handle both regular and multi-part files
                    # e.g., "users.json" or "users_part1.json"
                    if filename.endswith(".json"):
                        base_name = filename.replace(".json", "")
                        # Remove _partN suffix if present
                        if "_part" in base_name:
                            collection_name = base_name.rsplit("_part", 1)[0]
                        else:
                            collection_name = base_name

                        if collection_name not in collection_files:
                            collection_files[collection_name] = []
                        collection_files[collection_name].append(filename)

                # Restore each collection
                for collection_name in sorted(collection_files.keys()):
                    files = sorted(collection_files[collection_name])
                    print(f"\n  Processing collection: {collection_name}")

                    if len(files) > 1:
                        print(f"    Found {len(files)} parts")

                    # Load all documents from all parts
                    all_documents = []
                    for file in files:
                        data = json.loads(zip_file.read(file))
                        all_documents.extend(data)
                        print(f"    Loaded {len(data):,} documents from {file}")

                    # Restore the collection
                    restore_collection(
                        db,
                        collection_name,
                        all_documents,
                        batch_size,
                        drop,
                    )

                print(f"\nRestore completed successfully!")
                print(f"Database: {db_name}")
                print(f"Collections restored: {len(collection_files)}")

            finally:
                client.close()

    except zipfile.BadZipFile:
        print(f"Error: Invalid ZIP file: {backup_file}", file=sys.stderr)
        sys.exit(1)


def main():
    """Main entry point."""
    args = parse_args()

    try:
        restore_database(
            args.backup_file,
            args.uri,
            args.database,
            args.drop,
            args.batch_size,
        )

    except KeyboardInterrupt:
        print("\nRestore cancelled by user", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
