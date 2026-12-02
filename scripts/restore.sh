#!/bin/sh
# scripts/backup.sh で取ったバックアップを、公開中のアプリに戻す。
#   scripts/restore.sh backups/<ファイル>.tar.gz
# 公開中の記録と画像は、バックアップの時点の中身にそっくり置き換わる (後から増えた記録は消える)。
# 戻す前に、今の中身も backups/ にバックアップを取る。
set -eu
FILE=${1:?使い方: scripts/restore.sh <バックアップ.tar.gz>}
FILE=$(cd "$(dirname "$FILE")" && pwd)/$(basename "$FILE")  # 呼び出した場所からの相対パスを解決する
cd "$(dirname "$0")/.."
APP=$(sed -n 's/^app = "\(.*\)"/\1/p' fly.toml)
REMOTE=/tmp/birdman-restore.tar.gz

echo "戻すバックアップを確かめます…"
(cd backend && uv run --quiet python -m app.backup verify "$FILE")

printf '%s の記録と画像を、このバックアップの中身に置き換えます。続けるならアプリ名 (%s) を入力: ' "$APP" "$APP"
read -r ANSWER
[ "$ANSWER" = "$APP" ] || { echo "中止しました。"; exit 1; }

echo "念のため、今の中身をバックアップします…"
scripts/backup.sh

fly ssh sftp put -a "$APP" "$FILE" "$REMOTE" >/dev/null
fly ssh console -a "$APP" -C "python -m app.backup restore $REMOTE"
fly ssh console -a "$APP" -C "rm -f $REMOTE" >/dev/null
echo "戻しました。"
