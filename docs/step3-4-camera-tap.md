# 手順 3〜4: 画面を見て、狙った場所を押す

**いまの本線は AirPlay (UxPlay)。** カメラは予備として残してある (`python tools/devilot.py source camera`)。

## AirPlay で見る (本線)

UxPlay (オープンソースの AirPlay 受信ソフト) を PC で裏に動かし、iPhone の画面そのものを受け取る。
ケーブルもカメラも要らない (iPhone と PC が同じネットワークにいればよい)。

```powershell
python tools/devilot.py airplay start   # UxPlay を窓なしで起動
# iPhone: コントロールセンター > 画面ミラーリング > Devilot
python tools/devilot.py calibrate       # 位置合わせ (ミラーリングをつなぎ直したらやり直す)
python tools/devilot.py shot out/now.png
python tools/devilot.py tap 233 1000
python tools/devilot.py airplay stop
```

- 映像は 608×1080 (iPhone の画面そのまま)。UxPlay が 1 コマずつ `out/frames/` に JPEG で書き、最新を読む
  (`-vs "jpegenc ! multifilesink ..."` で、窓に出す代わりにファイルへ書かせている)
- AssistiveTouch のポインターもミラーリングに映るので、カメラのときと同じ校正・直しが使える
- **`calibrate` は設定アプリのトップなど、明るくて単純な画面で行う。ホーム画面は不可。**
  iOS はポインターが乗ったアイコンやウィジェットを大きくするので、その輪郭をポインターと取り違えて失敗する
- 1 単位 = 1.29 px (横) / 1.26 px (縦)。別の PC で測ったときは 1.32 px (縦横とも。2026-12-22)。Safari のアイコンを `tap` → 1 回の直しで 2 px 以内、Safari が開いた (2026-12-21)
- 初回だけ Windows ファイアウォールで `uxplay.exe` を許可する

### UxPlay の入手と安全確認 (2026-12-21)

| もの | どこから | 確認 |
|---|---|---|
| MSYS2 (ビルド環境) `C:\msys64` | GitHub msys2/msys2-installer 2026-12-16 | SHA256 一致 / GPG 署名 Good (主鍵 `0EBF 782C 5D53 F7E5 FB02 A667 46BD 761F 7A49 B0EC`、公式サイト記載と一致) / Defender 異常なし |
| MSYS2 の部品 (gcc, cmake, GStreamer など) | pacman | `SigLevel = Required` (署名がないと入らない) / `C:\msys64` 全体を Defender で検査、異常なし |
| UxPlay | GitHub FDH2/UxPlay、コミット `026f9ba` に固定 (1.74 系、Bonjour 不要の版) | ビルド中にネットから取る仕組みなし・submodule なし / できた `uxplay.exe` を Defender で検査、異常なし (SHA256 `44E7465F…3224`) |

組み立て方: [uxplay-windows.md](uxplay-windows.md)

ライセンス: UxPlay は GPLv3。Devilot からは別プログラムとして起動しているだけ。

## カメラで見る (予備)

AirPlay の代わりに、**中継役の Pixel のカメラで iPhone の画面を撮る**。
PC は `adb exec-out screencap` でカメラの映像を受け取る。座標はすべて「その映像の上の px」で指定する。

道具: [`tools/devilot.py`](../tools/devilot.py) (Python 3, `opencv-python`, `numpy`)

## 準備

1. Relay の常駐サービスが動いていて、iPhone とつながっている (通知に「接続中」)
2. Pixel のカメラアプリを前に出し、iPhone の画面全体が映るように置く (置いたら動かさない)
3. 位置合わせ:

```powershell
python tools/devilot.py calibrate
```

ポインターを「隅 → 基準点 → 右へ 150 → 下へ 150」と動かし、映像で位置を測って `out/calibration.json` に残す。
確かめ用の絵は `out/calibration.png` (黄色 = 見つけた iPhone の画面、赤 = 基準点、緑 = 右、青 = 下)。
**カメラか iPhone が動いたら、やり直す。**

## 使う

```powershell
python tools/devilot.py shot out/now.png     # 今の映像を撮る → 押したい所の座標を読む
python tools/devilot.py point 606 706         # そこへポインターを動かすだけ
python tools/devilot.py tap 606 706           # 押す
```

`tap` の流れ:

1. 左上の隅へ寄せ、基準点へ 10 ずつゆっくり動かす (加速させない)
2. 校正の対応で、狙う所までの量を計算して動かす
3. 映像でポインターを探し、ずれていれば直す (最大 2 回)
4. クリック

## 結果 (2026-12-21)

| 狙った所 | 1 回目のずれ | 直したあと |
|---|---|---|
| 上の「⋯」ボタン | 5.7 px | 1.6〜2.4 px |
| 下の鉛筆 | 8.9 px | 1.4 px |
| 画面の中ほど | 9.2 px | 1.9 px |

- 1 単位 = 映像上 0.94 px (縦横ほぼ同じ。カメラのときの値で、AirPlay では約 1.3 px)
- 「⋯」を `tap` → メニューが開いた
- 遠い所ほど 1 回目のずれが大きい (カメラが斜めから撮っているため)。直しの 1 回で 2 px 前後に収まる

## 分かっていること

- **ボタンの上ではポインターが丸く映らない。** iOS はポインターをボタンに吸いつけ、ボタンの強調表示に変える。
  そのため直しの段で「見つけられません」と出ることがあるが、たいていはボタンの上に乗っている
- 暗い画面の上のポインターは見つけにくい (明るくなった所も候補にして、居るはずの位置の近くを選んでいる)
- カメラの映像は斜めで小さい。細かい文字を読むには、カメラを近づけるか 2 倍ズームにする
