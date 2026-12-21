# 手順 5: 手順ファイルを書いて流す

道具: [`tools/scenario.py`](../tools/scenario.py)。手順ファイルは YAML で [`scenarios/`](../scenarios) に置く。

```powershell
python tools/scenario.py scenarios/example-open-page.yaml
```

結果は `out/runs/<日時>/report.html` に出る。手順ごとに、終わったあとの画面・OK/NG・かかった秒・メモが並ぶ。
1 つ失敗したらそこで止まる (終了コード 1)。

## 書ける手順

| 手順 | 例 | 中身 |
|---|---|---|
| `shot` | `shot: 紹介ページ` | 名前をつけて撮る (どの手順も終わったら撮るが、名前つきで残したいとき) |
| `tap` | `tap: [233, 1000]` | 映像上の座標を押す (位置合わせ・直しつき) |
| `tap` (絵) | `tap: {image: templates/x.png}` | 映像の中から絵を探し、その真ん中を押す |
| `tap` (あれば) | `tap: {image: templates/x.png, optional: true}` | 絵があれば押す。なければ飛ばす (出たり出なかったりする案内など) |
| `key` | `key: cmd+l` | キー。`enter` `esc` `tab` `backspace` `space` 矢印、`cmd+`/`shift+` など |
| `type` | `type: hello` | 文字を打つ (英数字と記号) |
| `open_url` | `open_url: https://…` | Safari が前にあるとき: ⌘L → 打つ → Enter |
| `wait` | `wait: 2` | 秒 |
| `wait_stable` | `wait_stable: 20` | 画面が 1 秒動かなくなるまで待つ (最大秒) |
| `wait_image` | `wait_image: {image: …, timeout: 30}` | 絵が出るまで待つ |
| `wait_image_gone` | `wait_image_gone: {image: …, timeout: 90}` | 絵が消えるまで待つ (読み込み中の表示など) |
| `expect_image` | `expect_image: templates/x.png` | 絵が映っているか確かめる (なければ NG) |

絵 (テンプレート) は、`python tools/devilot.py shot out/now.png` で撮った画面から切り抜いて `scenarios/templates/` に置く。
一致度 0.75 以上を「ある」とする (手順ごとに `{image: …, min: 0.9}` で変えられる)。大きさを変えながら探すので、iPhone で切り抜いた絵が Android でも使える。

公開しない手順 (社内のサイトなど) は `scenarios/local/` に置く。ここは git に入らない。

## 結果 (2026-12-21)

iPhone 16e の Safari で、ブラウザゲームを開く → 紹介ページのボタンを絵で探して押す → 読み込みを待つ → スタート画面まで。11 手順すべて OK、約 20 秒。

## 分かったこと

- 動きのあるページ (きらきら光る演出など) では、ポインター探しがアニメーションを取り違えることがあった。
  → 見込み位置の近く (45 px 以内) だけを探し、見えなければ見込みを信じるようにして解決
- `wait_stable` は、止まった「読み込み中」画面でも落ち着いたと判断してしまう。読み込みは `wait_image_gone` か、読み込みのあとに出る絵を `wait_image` で待つ
- 本番のサイトでアカウントや会員を作る手順は、流すたびにデータが増える。ステージングで流す
- Basic 認証のかかったサイトは、**最初の 1 回は端末で人が入力する** (Devilot はパスワードを打たない)。一度入れれば、ブラウザがしばらく覚えている
- iPhone を PC にケーブルでつないでいると「写真やビデオへのアクセスを許可しますか?」が出て、キー入力を横取りすることがある。AirPlay にケーブルは要らないので、抜いておく
