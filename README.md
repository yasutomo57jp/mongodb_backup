# MongoDB Backup Tool

MongoDBデータベースを圧縮JSON形式でバックアップするツールです。大きなコレクションを自動的に分割して、普通のPCでも扱えるようにします。

## 特徴

- データベース全体を一括バックアップ
- JSON形式で出力（人間が読める、他ツールで加工可能）
- ZIP圧縮で容量削減
- 大きなコレクションを自動分割（メモリ効率的）
- バッチ処理で安定動作
- メタデータファイル付き（バックアップ情報を記録）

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

### 基本的な使い方

```bash
# URIにデータベース名を含める場合
uv run main.py mongodb://localhost:27017/mydb backup.zip

# データベース名をオプションで指定する場合
uv run main.py mongodb://localhost:27017 backup.zip --database mydb

# データベースを選択する場合（インタラクティブ）
uv run main.py mongodb://localhost:27017 backup.zip
```

### オプション

```bash
# ヘルプを表示
uv run main.py --help

# バッチサイズを変更（デフォルト: 1000）
uv run main.py mongodb://localhost:27017/mydb backup.zip --batch-size 500

# ファイル分割の閾値を変更（デフォルト: 10000ドキュメント/ファイル）
uv run main.py mongodb://localhost:27017/mydb backup.zip --max-docs-per-file 5000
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

`--batch-size`と`--max-docs-per-file`を減らしてください：

```bash
uv run main.py mongodb://localhost:27017/mydb backup.zip --batch-size 200 --max-docs-per-file 2000
```

### 大きなドキュメント

個々のドキュメントが大きい場合、`--batch-size`を減らしてください。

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
# 開発モードで実行
uv run main.py <args>
```

### 依存関係の追加

```bash
uv add <package-name>
```
