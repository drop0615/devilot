# 手順 6〜7: Android でも同じ手順を流す / Claude Code から使う

## 6. Android (adb で直接)

Android は外から操作する正式な道 (adb) があるので、マウスもミラーリングも使わない。

- 画面: `adb exec-out screencap`、押す: `adb shell input tap`、文字: `input text`、キー: `input keyevent`、URL: `am start -a VIEW`
- 座標はスクリーンショットの px そのまま (位置合わせは要らない)
- 端末の切り替え: `python tools/devilot.py target android` か、環境変数 `DEVILOT_TARGET=android`
  - 複数つないでいるとき: 操作する端末 `DEVILOT_ANDROID_SERIAL`、iPhone の中継役 `DEVILOT_RELAY_SERIAL`
- キーは `enter esc back home tab backspace space up down left right` (⌘ などの修飾キーは無い)

```powershell
$env:DEVILOT_TARGET = "android"
python tools/scenario.py scenarios/example-open-page.yaml
```

### 同じ手順ファイルを両方で通すために

- **絵探しは大きさを変えながら探す。** 絵は iPhone の映像 (幅 608) から切り抜いてあり、Android (幅 1080) では映像を幅 608 にそろえ、絵を 0.6〜1.4 倍に変えて探す
- **一致度の下限は 0.75。** Safari と Chrome でフォントや絵文字 (▶) の描き方が違い、同じボタンでも 0.80 ほどになる。厳しくしたい手順は `{image: …, min: 0.9}`
- **出るかどうか分からない画面は `optional: true`。** ゲームの紹介ページなどは、前に来たことがあると出ないことがある
- **一瞬で終わる画面を待たない。** Pixel 9a では読み込み画面が撮る前に消えた。読み込みのあとに出るものを `wait_image` で待つ

### 結果 (2026-12-21)

ブラウザゲームのステージングを開いてスタート画面まで進む手順を、MCP 経由で両方に流して成功。

| 端末 | ブラウザ | 結果 | かかった時間 |
|---|---|---|---|
| iPhone 16e (中継 + AirPlay) | Safari | 7 手順 OK (紹介ページは出ず、飛ばした) | 約 9 秒 |
| Pixel 9a (adb) | Chrome | 7 手順 OK (紹介ページで「今すぐ無料で遊ぶ」を押した) | 約 25 秒 |

Basic 認証は、どちらの端末も最初の 1 回は人が入力した。

## 7. Claude Code から使う (MCP)

[`tools/mcp_server.py`](../tools/mcp_server.py) を、プロジェクトの [`.mcp.json`](../.mcp.json) に `devilot` として登録してある。
このフォルダで Claude Code を開き直すと、サーバーを使ってよいか聞かれるので許可する。

| ツール | すること |
|---|---|
| `devilot_status` | 既定の端末、adb、中継の Bluetooth、UxPlay、位置合わせの状態 |
| `devilot_screenshot(device)` | 画面を撮って画像で返す (幅 608 まで縮める) |
| `devilot_tap(x, y, device)` | 押す。座標は直前の `devilot_screenshot` の画像の上の px |
| `devilot_type(text, device)` | 文字を打つ (英数字と記号) |
| `devilot_key(key, device)` | キー (`enter`, `cmd+l`, `back` など) |
| `devilot_open_url(url, device)` | ブラウザで開く |
| `devilot_run_scenario(path, device)` | 手順ファイルを流して、結果と report.html の場所を返す |
| `devilot_relay_restart()` | 中継と iPhone の Bluetooth が切れたとき起こし直す |
| `devilot_relay_keyboard(on)` | 中継がキーボードも名乗るか (既定オフ = マウスだけ)。iPhone で打つ・キーを押すときだけオン |

`device` は `iphone` か `android` (空なら `out/target.txt` の既定)。

頼み方の例: 「devilot で scenarios/example-open-page.yaml を iPhone と Android の両方に流して、違いがあれば教えて」「iPhone の画面を見て、設定ボタンを押して」

## 使う前の準備 (毎回)

1. Pixel を USB でつなぐ (adb)。中継の通知が「接続中: iPhone…」か確かめる。「待機中」なら `python tools/devilot.py relay restart`
2. iPhone を使うなら: `python tools/devilot.py airplay start` → iPhone で画面ミラーリング > Devilot → `python tools/devilot.py calibrate`
3. iPhone は PC にケーブルでつながない (写真へのアクセス確認が出て、キー入力を横取りする)
