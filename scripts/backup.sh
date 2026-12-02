#!/bin/sh
# 公開中の記録と投稿画像を、手元の backups/ に取り出す。
#   scripts/backup.sh            → backups/<アプリ名>-<日時>.tar.gz
#   scripts/backup.sh <保存先>
# 戻すときは scripts/restore.sh。
set -eu
OUT=${1:-}
[ -z "$OUT" ] || OUT=$(cd "$(dirname "$OUT")" && pwd)/$(basename "$OUT")  # 呼び出した場所からの相対パスを解決する
cd "$(dirname "$0")/.."
APP=$(sed -n 's/^app = "\(.*\)"/\1/p' fly.toml)
OUT=${OUT:-$PWD/backups/$APP-$(date +%Y%m%d-%H%M%S).tar.gz}
REMOTE=/tmp/birdman-backup.tar.gz
mkdir -p "$(dirname "$OUT")"

# アクセスが無いとマシンは止まっているので、先に起こす
curl -fsS -m 60 -o /dev/null "https://$APP.fly.dev/api/health"

echo "公開中のマシンでバックアップを作ります…"
fly ssh console -a "$APP" -C "python -m app.backup create $REMOTE"
fly ssh sftp get -a "$APP" "$REMOTE" "$OUT" >/dev/null
fly ssh console -a "$APP" -C "rm -f $REMOTE" >/dev/null

echo "手元で中身を確かめます…"
(cd backend && uv run --quiet python -m app.backup verify "$OUT")
chmod 600 "$OUT"  # パイロット名などが入るので、自分だけが読めるようにする
echo "保存しました: $OUT"
