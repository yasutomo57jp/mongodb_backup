# MongoDB Backup & Restore Tools

MongoDBデータベースを圧縮JSON形式でバックアップ・復元するツール群です。大きなコレクションを自動的に分割して、普通のPCでも扱えるようにします。

## 特徴

### バックアップ (dump.py)
- データベース全体または複数のデータベースを一括バックアップ
- JSON形式で出力（人間が読める、他ツールで加工可能）
- ZIP圧縮で容量削減
- 大きなコレクションを自動分割（メモリ効率的）
- バッチ処理で安定動作
- メタデータファイル付き（バックアップ情報を記録）

### 復元 (restore.py)
- ZIPバックアップからデータベースを復元
- 分割されたコレクションを自動的に統合
- バッチ処理で効率的に挿入
- 既存コレクションの削除オプション（--drop）
- ターゲットデータベース名の変更が可能

## インストール

### 前提条件

- Python 3.13以上
- [uv](https://github.com/astral-sh/uv)

### セットアップ

```bash
# 依存関係のインストール
uv sync
```

## 使い方

### バックアップ (dump.py)

#### 基本的な使い方

```bash
# URIにデータベース名を含める場合
uv run dump.py mongodb://localhost:27017/mydb backup.zip

# データベース名をオプションで指定する場合
uv run dump.py mongodb://localhost:27017 backup.zip --database mydb

# データベースを選択する場合（インタラクティブ）
uv run dump.py mongodb://localhost:27017 backup.zip
```

#### すべてのデータベースをバックアップ

```bash
# インタラクティブモードで起動し、"all"を選択
uv run dump.py mongodb://localhost:27017 backup.zip

# 出力例:
# Available databases:
#   1. mydb1
#   2. mydb2
#   3. mydb3
#   all. All databases
# Select database number (or 'all'): all
#
# 結果: backup_mydb1.zip, backup_mydb2.zip, backup_mydb3.zip が生成される
```

#### オプション

```bash
# ヘルプを表示
uv run dump.py --help

# バッチサイズを変更（デフォルト: 1000）
uv run dump.py mongodb://localhost:27017/mydb backup.zip --batch-size 500

# ファイル分割の閾値を変更（デフォルト: 10000ドキュメント/ファイル）
uv run dump.py mongodb://localhost:27017/mydb backup.zip --max-docs-per-file 5000
```

### 復元 (restore.py)

#### 基本的な使い方

```bash
# バックアップから復元（元のデータベース名を使用）
uv run restore.py backup.zip mongodb://localhost:27017

# 別のデータベース名で復元
uv run restore.py backup.zip mongodb://localhost:27017 --database newdb

# 既存のコレクションを削除してから復元
uv run restore.py backup.zip mongodb://localhost:27017 --drop
```

#### オプション

```bash
# ヘルプを表示
uv run restore.py --help

# バッチサイズを変更（デフォルト: 1000）
uv run restore.py backup.zip mongodb://localhost:27017 --batch-size 500

# 既存コレクションを削除してから復元
uv run restore.py backup.zip mongodb://localhost:27017 --drop
```

## 出力形式

バックアップファイル（ZIP）には以下が含まれます：

```
backup.zip
├── _metadata.json              # バックアップ情報（タイムスタンプ、コレクション一覧など）
├── collection1.json            # コレクション1のデータ
├── collection2.json            # コレクション2のデータ
├── large_collection_part1.json # 大きなコレクション（分割1）
├── large_collection_part2.json # 大きなコレクション（分割2）
└── ...
```

### メタデータファイル例

```json
{
  "database": "mydb",
  "timestamp": "2025-12-09T16:30:00.123456",
  "collections": ["users", "posts", "comments"],
  "total_collections": 3
}
```

### コレクションファイル例

```json
[
  {
    "_id": "507f1f77bcf86cd799439011",
    "name": "John Doe",
    "email": "john@example.com",
    "created_at": "2025-01-15T10:30:00"
  },
  {
    "_id": "507f1f77bcf86cd799439012",
    "name": "Jane Smith",
    "email": "jane@example.com",
    "created_at": "2025-01-16T14:20:00"
  }
]
```

## パフォーマンスとメモリ管理

### バッチ処理

ドキュメントは`--batch-size`で指定した数ずつMongoDBから取得されます（デフォルト: 1000）。これによりメモリ使用量を抑えます。

### ファイル分割

コレクションのドキュメント数が`--max-docs-per-file`を超える場合、自動的に複数のファイルに分割されます（デフォルト: 10000）。

例：20000ドキュメントのコレクション → `collection_part1.json`（10000件）+ `collection_part2.json`（10000件）

### 推奨設定

| データベースサイズ | batch-size | max-docs-per-file |
|-------------------|------------|-------------------|
| 小規模（〜1GB）    | 1000       | 10000             |
| 中規模（1-10GB）   | 500        | 5000              |
| 大規模（10GB〜）   | 200        | 2000              |

## トラブルシューティング

### 接続エラー

```bash
Error: Failed to connect to MongoDB: ...
```

- MongoDBサーバーが起動しているか確認
- URI、ホスト、ポートが正しいか確認
- ネットワーク接続を確認

### メモリ不足

`--batch-size`と`--max-docs-per-file`（dump.pyのみ）を減らしてください：

```bash
# バックアップ時
uv run dump.py mongodb://localhost:27017/mydb backup.zip --batch-size 200 --max-docs-per-file 2000

# 復元時
uv run restore.py backup.zip mongodb://localhost:27017 --batch-size 200
```

### 大きなドキュメント

個々のドキュメントが大きい場合、`--batch-size`を減らしてください。

### 復元時のエラー

```bash
Error: Invalid backup file (missing _metadata.json)
```

バックアップファイルが破損しているか、dump.pyで作成されたものではありません。正しいバックアップファイルを使用してください。

## 技術仕様

- **フォーマット**: JSON（UTF-8、ensure_ascii=False）
- **圧縮**: ZIP（DEFLATED、圧縮レベル9）
- **エンコーディング**:
  - ObjectId → 文字列
  - datetime → ISO 8601形式
  - bytes → UTF-8デコード

## ライセンス

このプロジェクトはMITライセンスの下で公開されています。

## 開発

### 実行

```bash
# バックアップツールを実行
uv run dump.py <args>

# 復元ツールを実行
uv run restore.py <args>
```

### 依存関係の追加

```bash
uv add <package-name>
```

## 使用例

### 完全なバックアップ・復元ワークフロー

```bash
# 1. データベースをバックアップ
uv run dump.py mongodb://localhost:27017/production backup_prod.zip

# 2. 開発環境に復元（別のデータベース名で）
uv run restore.py backup_prod.zip mongodb://localhost:27017 --database dev --drop

# 3. すべてのデータベースをバックアップ
uv run dump.py mongodb://localhost:27017 all_dbs.zip
# → "all"を選択

# 4. 複数のバックアップファイルから特定のデータベースを復元
uv run restore.py all_dbs_mydb1.zip mongodb://localhost:27017
uv run restore.py all_dbs_mydb2.zip mongodb://localhost:27017
```
