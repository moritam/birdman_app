# 鳥人間グランプリ

機体の設計図（手描きスケッチでも OK）を投稿すると、審査員役の Claude が翼や構造を採点し、
琵琶湖の高さ 10m のプラットフォームから飛び立ったときの推定飛行距離を計算する Web アプリです。
飛行の様子はアニメーションで再生され、記録はランキングに残ります。

設計図が手元にない人は、アプリの「設計する」画面でスライダー（翼幅・翼弦・尾翼・重心・プロペラなど）を
動かして作れます。寸法入りの三面図と諸元表が描かれ、その図面が画像として審査に出されます。
「手描きで設計」に切り替えると、方眼紙にペン・直線・文字で自由に描けます（スライダーの図面を下書きにすることもできます）。

## 構成

| ディレクトリ | 内容 |
| --- | --- |
| `backend/` | FastAPI の API サーバー（Python 3.11+、uv で管理） |
| `frontend/` | Vue 3 + Vite + Tailwind CSS の SPA |

```
backend/app/
  main.py      API のエンドポイント、入力チェック、投稿回数の制限
  images.py    投稿画像の検査と作り直し（位置情報などのメタデータ削除、回転補正、縮小）
  judge.py     設計図の審査（ClaudeJudge: 本番 / FakeJudge: 開発・テスト用）
  physics.py   採点から飛行距離と飛行経路を計算
  db.py        SQLite への飛行記録の保存
frontend/src/
  views/HomeView.vue     投稿フォームとトップ 5
  views/DesignView.vue   設計画面（スライダーで機体を設計し、図面を PNG にして投稿）
  components/BlueprintDrawing.vue  設計値から三面図と諸元表を SVG で描く
  components/SketchPad.vue         手描きのキャンバス（ペン・直線・文字・消しゴム、元に戻す、PNG 書き出し）
  design.js              設計パラメータの定義と、翼面積・尾翼容積比などの計算
  views/FlightView.vue   飛行アニメーションと審査結果
  views/RankingView.vue  ランキング
  components/FlightCanvas.vue  飛行アニメーション（設計図の画像を機体にして Canvas で描く）
  components/RankingTable.vue  ランキングの表
```

### 距離の決まり方

Claude には距離を直接答えさせず、6 項目（翼面積・アスペクト比・構造・重心バランス・安定性・推進機構）を
0〜10 点で採点させます。距離は `physics.py` がその点数から計算します。

- 滑空距離 = 10m × 滑空比（採点の加重平均から 1.5〜25）
- 人力プロペラ機は、推進機構の点数に応じて巡航距離（最大 40km）が加わる
- 当日の風（±3 m/s）と運（±10%）で変動する。ただし**同じ画像なら同じ結果**になる（風と運の乱数を画像から決める）。
  2 回目以降は過去の審査結果を使い回すので、API 料金もかからない。審査の基準を変えたら `judge.py` の `JUDGE_VERSION` を更新する
- 審査員が予想した失敗（失速・きりもみ・急降下・空中分解）で距離が縮む。構造が 2 点以下だと必ず空中分解する
- 飛行機の設計図ではない画像は、ほぼ真下に着水する

## セットアップ

必要なもの: [uv](https://docs.astral.sh/uv/)、Node.js 20.19 以上（Vite 8 の要件）

```sh
cd backend && uv sync
cd ../frontend && npm install
```

Claude で審査するには、`backend/.env` に API キーを書きます（このファイルは git に含めません）。

```sh
ANTHROPIC_API_KEY=sk-ant-...
```

## 開発時の起動

ターミナルを 2 つ使います。

```sh
# API サーバー (http://127.0.0.1:8000)
cd backend && uv run uvicorn app.main:app --reload

# フロントエンド (http://localhost:5180)。/api と /uploads は 8000 番に転送される
cd frontend && npm run dev
```

API キーなしで動かす場合や、API 料金をかけずに試す場合は、Fake 審査を使います。
画像のハッシュから決まった点数が付きます。

```sh
cd backend && BIRDMAN_FAKE_JUDGE=1 uv run uvicorn app.main:app --reload
```

## 本番での起動

### Docker で動かす（おすすめ）

フロントエンドのビルドからサーバーの起動までを 1 つのイメージにまとめています。

```sh
docker build -t birdman .
docker run -d -p 8000:8000 -v birdman-data:/data \
  -e ANTHROPIC_API_KEY=sk-ant-... \
  -e BIRDMAN_ADMIN_TOKEN=$(openssl rand -hex 24) \
  -e BIRDMAN_PUBLIC_URL=https://your-domain.example \
  birdman
```

公開先を選ぶときの注意:

- **消えないディスクが必要**です。SQLite と投稿画像を `/data` に保存するので、ボリューム（永続ディスク）を `/data` に割り当ててください。
  再起動のたびにディスクが消える環境（ディスクなしのサーバーレスなど）では、記録がすべて失われます。
- **インスタンスは 1 台**で動かしてください。SQLite と投稿回数の制限（メモリ上で数える）は、複数台に分けることを想定していません。
- 死活監視には `GET /api/health` を使えます。

### Fly.io に公開する

リポジトリの `fly.toml` に、東京リージョン・消えないディスク・ヘルスチェック込みの設定を用意しています。
アカウント作成と支払い方法の登録は、ご自身で行ってください。

```sh
# 1. CLI を入れてログインする (初回はアカウント作成)
brew install flyctl
fly auth login

# 2. アプリを作る。名前は世界で一意にする必要がある
fly apps create <アプリ名>
#    → fly.toml の app と BIRDMAN_PUBLIC_URL (https://<アプリ名>.fly.dev) を書き換える

# 3. SQLite と投稿画像を置くディスク (1GB) を東京に作る
fly volumes create birdman_data --region nrt --size 1

# 4. 秘密の値を登録する。API キーは画面やシェルの履歴に出さないよう .env から読み込む
grep '^ANTHROPIC_API_KEY=' backend/.env | fly secrets import --stage
TOKEN=$(openssl rand -hex 24); fly secrets set BIRDMAN_ADMIN_TOKEN="$TOKEN" --stage
echo "$TOKEN"   # 記録の削除に使う。パスワード管理ソフトなどに保管する

# 5. デプロイする (ディスクを使うので 1 台だけで動かす)
fly deploy --ha=false
fly open
```

- アクセスが無いときはマシンが止まり、次のアクセスで数秒かけて起動します（料金を抑えるため）。
  かかるのは主にディスクと動いている時間の分です。最新の料金は Fly.io の料金ページで確認してください。
- 審査の API 料金を抑えるため、`fly.toml` の `BIRDMAN_JUDGE_MODEL` は `haiku` にしています。変えたいときは書き換えてデプロイし直します。
- API 料金の歯止めとして、審査はサイト全体で 1 日 100 件までです（`fly.toml` の `BIRDMAN_DAILY_LIMIT`）。
- 投稿回数の制限は、Fly のプロキシが付ける `Fly-Client-IP` で数えます（`BIRDMAN_CLIENT_IP_HEADER`）。
- ディスクは Fly が毎日スナップショットを取ります（`fly volumes snapshots list <ボリューム ID>`）。
- 更新するときは、もう一度 `fly deploy --ha=false` を実行します。

### 記録のバックアップ

Fly が毎日取るディスクのスナップショット（5 日分）とは別に、記録と投稿画像を手元に取り出せます。
アプリやディスクを誤って消しても、手元のファイルから戻せます。

```sh
scripts/backup.sh                          # → backups/<アプリ名>-<日時>.tar.gz (Git 管理外)
scripts/restore.sh backups/<ファイル>.tar.gz  # 公開中の記録と画像を、その時点の中身に置き換える
```

- `restore.sh` は、確認のためにアプリ名の入力を求め、置き換える前に今の中身もバックアップします。
  バックアップより後に増えた記録と画像は消えます。
- バックアップにはパイロット名や投稿画像が入るので、ファイルは自分だけが読める権限で保存します。共有しないでください。
- どちらも `fly ssh` を使うので、`fly auth login` 済みの端末で実行します。

### Docker を使わずに動かす

フロントエンドをビルドすると、FastAPI が `frontend/dist` を一緒に配信します。

```sh
cd frontend && npm run build
cd ../backend && uv run uvicorn app.main:app --host 0.0.0.0 --port 8000
```

### リバースプロキシの後ろに置くとき

投稿回数の制限（`BIRDMAN_RATE_LIMIT`）は接続元 IP ごとに数えます。nginx やクラウドのロードバランサーの後ろに置くと、
そのままでは全員がプロキシの IP に見え、全員まとめて制限されてしまいます。
uvicorn に、どのプロキシの `X-Forwarded-For` を信用するかを指定してください。

```sh
# 同じマシンの nginx から転送する場合 (既定値の 127.0.0.1 のままでよい)
uv run uvicorn app.main:app --port 8000

# 別ホストのプロキシから転送する場合は、そのアドレスを指定する
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000 --forwarded-allow-ips 10.0.0.0/8
```

`--forwarded-allow-ips '*'` は、アプリにプロキシ経由でしか届かない構成のときだけ使ってください。
直接届く構成だと、誰でもヘッダーで IP を偽って制限をすり抜けられます。

プロキシが接続元 IP を専用のヘッダーに入れてくれる場合（Fly.io の `Fly-Client-IP`、Cloudflare の `CF-Connecting-IP` など）は、
`BIRDMAN_CLIENT_IP_HEADER` にそのヘッダー名を指定するのが確実です。
利用者が送った値はプロキシが上書きするので、偽れません。

## 不適切な投稿への対策

投稿された画像・機体名・パイロット名は、誰でも見られるランキングに載ります。

- **画像**: 審査員の Claude が、暴力的・性的・差別的な内容、実在の人物の顔写真、個人情報が写った画像を判定し、投稿を拒否します（記録も画像も残りません）。
- **パイロット名**: `BIRDMAN_NG_WORDS_FILE` に NG ワードのファイル（UTF-8、1 行 1 語、`#` で始まる行は無視）を指定すると、
  それを含む名前を拒否します。全角・半角、大文字・小文字、空白や記号の有無の違いはまとめて判定します。NG ワードの一覧はリポジトリに含めていません。
- **すり抜けた投稿の削除**: `BIRDMAN_ADMIN_TOKEN` を設定すると、運営者が記録を削除できます（画像も消えます）。未設定なら削除 API は無効です。

- **計器盤**: 同じトークンで `/admin` ページを開くと、日ごとの投稿数・審査実行回数・キャッシュ（審査結果の使い回し）命中率・使用モデルを見られます（トークンはこのタブの sessionStorage にだけ保存）。

```sh
curl -X DELETE -H "Authorization: Bearer $BIRDMAN_ADMIN_TOKEN" https://your-domain.example/api/flights/123
```

## 環境変数

| 変数 | 既定値 | 内容 |
| --- | --- | --- |
| `ANTHROPIC_API_KEY` | なし | Claude API のキー（Fake 審査では不要） |
| `BIRDMAN_FAKE_JUDGE` | なし | `1` にすると Claude を呼ばずに Fake 審査を使う |
| `BIRDMAN_JUDGE_MODEL` | `opus` | 審査に使うモデル。`opus` (Opus 5.5・最も丁寧) / `sonnet` (Sonnet 5.5) / `haiku` (Haiku 5.5・最も安い)。Haiku では誤拒否時のサーバー側フォールバックは使われない。切り替えると、同じ画像でも審査し直す |
| `BIRDMAN_DATA_DIR` | `backend/data` | SQLite と投稿画像の保存先 |
| `BIRDMAN_RATE_LIMIT` | `10` | IP ごとの 1 時間あたりの投稿上限（`0` で無制限） |
| `BIRDMAN_DAILY_LIMIT` | `100` | サイト全体の 1 日（日本時間）あたりの審査上限（`0` で無制限）。審査の失敗や拒否も数える。同じ画像で前の審査結果を使い回す投稿は数えず、上限に達した後も受け付ける |
| `BIRDMAN_ADMIN_TOKEN` | なし | 記録を削除するための運営者用トークン。未設定なら削除 API は無効 |
| `BIRDMAN_NG_WORDS_FILE` | なし | パイロット名の NG ワードのファイルのパス |
| `BIRDMAN_CLIENT_IP_HEADER` | なし | 接続元 IP を読むヘッダー名（例: Fly.io では `Fly-Client-IP`）。投稿回数の制限に使う。プロキシが必ず上書きするヘッダーだけを指定する |
| `BIRDMAN_PUBLIC_URL` | アクセスされた URL | 公開 URL（例: `https://your-domain.example`）。SNS のプレビュー画像の絶対 URL に使う。プロキシの後ろでは設定する |
| `FORWARDED_ALLOW_IPS` | `127.0.0.1` | `X-Forwarded-For` を信用するプロキシのアドレス（uvicorn の設定。「リバースプロキシの後ろに置くとき」参照） |

## API

| メソッド | パス | 内容 |
| --- | --- | --- |
| `POST` | `/api/flights` | 設計図を投稿して飛行する（multipart: `pilot_name`, `image`、任意で `glyph`）。`glyph` は「文字から設計」の文字 1 文字で、記録・ランキング・カード画像の印に使うだけ（審査や距離には影響しない）。画像は PNG・JPEG・GIF・WebP、15MB まで（保存前に縮小し、位置情報などを削除）。同じパイロットの過去の記録と見た目がほぼ同じ（dHash のハミング距離 5 以下）なら、応答に `similar_to: {flight_id, hamming}` が付く（拒否はせず知らせるだけ） |
| `POST` | `/api/flight-jobs` | `POST /api/flights` の非同期版。入力検査とレート制限は同じ（誤りは同期的に 422 / 429）で、通れば `202` で `{job_id, status: "judging"}` をすぐ返し、審査は裏で行う。ジョブはメモリ内管理（単一インスタンス前提・再起動で消える・最新 200 件まで） |
| `GET` | `/api/flight-jobs/{job_id}` | 審査の状況をポーリングで取る。`{job_id, status, flight, error}`。`status` は `judging`（審査中）・`done`（`flight` に `POST /api/flights` と同じ記録）・`error`（`error` に利用者向けの文言）。無い id は 404 |
| `GET` | `/api/flights?limit=50` | ランキング（距離の降順、最大 200 件）。`period=week\|month\|season`（直近 7 日・30 日・今月 (UTC) の大会）、`type=glider\|human_powered_prop`、`pilot=<名前>`、`glyph=true`（文字から設計の機体だけ）で絞り込める。順位は期間・種類で絞った中での順位で、`pilot` はその順位のまま本人の記録だけを返す |
| `GET` | `/api/hall-of-fame` | 殿堂入り。終わったシーズン（記録の `created_at` の年月 `YYYY-MM`、UTC）の上位 10 件を `[{season, entries}]` で新しい順に返す。呼ぶと、まだ締めていない過去のシーズンを自動で締める（記録は消さず、`hall_of_fame` 表に固定保存する） |
| `GET` | `/api/pilots/{name}` | パイロット個人ページ用のまとめ。飛行回数・自己ベスト（距離と記録 ID）・初飛行日と最終飛行日・履歴（古い順）・失敗種別ごとの件数・よくある失敗（`none` を除く）を返す。記録が無ければ 404 |
| `GET` | `/api/flights/{id}` | 飛行記録の詳細（講評・採点・飛行経路・順位を含む。同じパイロットの前回の記録の要約 `previous` 付き。無ければ `null`） |
| `GET` | `/api/flights/{id}/card.png` | シェア用のカード画像（1200×630。機体名・距離・順位入り。SNS のプレビューに使う） |
| `DELETE` | `/api/flights/{id}` | 記録の削除（運営者用。`Authorization: Bearer <BIRDMAN_ADMIN_TOKEN>`） |
| `GET` | `/api/admin/stats?days=30` | 運営用の計器盤の数字（運営者用。`Authorization: Bearer <BIRDMAN_ADMIN_TOKEN>`）。直近 `days` 日（1〜366、UTC の日付）の日ごとの投稿数・審査実行回数・キャッシュ命中数と、合計・命中率、モデル別の審査回数 |
| `POST` | `/api/admin/seasons/close` | 終わったシーズンを今すぐ締める（運営者用）。`{"closed": ["YYYY-MM", ...]}` を返す |
| `GET` | `/api/health` | 死活監視用 |
| `GET` | `/uploads/{file}` | 投稿された設計図の画像 |

飛行記録のページ（`/flights/{id}`）は、SNS でリンクを貼ったときに記録のカード画像（`card.png`）がプレビュー表示されるよう、
サーバーが記録に合わせた OGP タグを埋め込んで返します。

## テスト

```sh
cd backend && uv run pytest
```

テストは Fake 審査を使うので、API キーがなくても実行でき、料金もかかりません。
Claude の審査部分 (`ClaudeJudge`) は、API クライアントを差し替えて応答の処理だけを確かめています。

`main` へのプッシュとプルリクエストでは、GitHub Actions がバックエンドのテストとフロントエンドのビルドを実行します
（`.github/workflows/ci.yml`）。

## ライセンス表記

シェア用カード画像の描画に、次のフォントを同梱しています（いずれも SIL Open Font License 1.1。全文は `backend/app/fonts/` にあります）。

- [Dela Gothic One](https://github.com/syakuzen/DelaGothic) — Copyright 2020 The Dela Gothic Project Authors
- [Anton](https://github.com/googlefonts/AntonFont) — Copyright 2020 The Anton Project Authors
