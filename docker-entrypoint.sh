#!/bin/sh
# 保存先 /data を、アプリを動かすユーザー (birdman) が書き込めるようにしてから起動する。
# Fly.io などのボリュームは root の持ち物として付くため、そのままでは記録を保存できない。
set -eu
if [ "$(id -u)" = "0" ]; then
  mkdir -p "${BIRDMAN_DATA_DIR:-/data}"
  chown -R birdman:birdman "${BIRDMAN_DATA_DIR:-/data}"
  # root の権限を捨てて birdman として起動する (追加のパッケージが要らないよう Python で行う)
  exec python3 -c 'import os, pwd, sys
u = pwd.getpwnam("birdman")
os.setgroups([]); os.setgid(u.pw_gid); os.setuid(u.pw_uid)
os.environ["HOME"] = u.pw_dir
os.execvp(sys.argv[1], sys.argv[1:])' "$@"
fi
exec "$@"
