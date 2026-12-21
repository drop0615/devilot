# UxPlay を Mac で入れる

> まだ Mac の実機では確かめていない。Windows で動いた形 ([uxplay-windows.md](uxplay-windows.md)) を Mac 向けに書き直したもの。
> 動いた・動かなかったは issue で教えてほしい。

## 1. Mac の「AirPlay レシーバー」をオフにする

Mac は最初から AirPlay を受け取る機能を持っていて、UxPlay と同じ通り道 (ポート) を使う。
システム設定 > 一般 > AirDrop と Handoff > **AirPlay レシーバー** をオフにする。

## 2. 部品を入れて組み立てる

[Homebrew](https://brew.sh/) で:

```bash
brew install cmake pkg-config libplist openssl@3 gstreamer
```

`gstreamer` には、Devilot が使う `jpegenc` と `multifilesink` (good プラグイン) も入っている。
iPhone から見つけてもらう仕組み (Bonjour) は macOS に最初から入っている。

Devilot の隣 (`../devilot-deps/uxplay`) に置くと、設定なしで見つかる:

```bash
git clone https://github.com/FDH2/UxPlay.git uxplay
cd uxplay
git checkout 026f9ba0a59d41002958e32f594c50d4be12c687   # Windows で確かめた版 (1.74 系)
mkdir -p build && cd build
cmake ..
make
```

ほかの場所に置いたとき、または `uxplay` が PATH にあるときは、そのまま見つかる。
見つからなければ `export DEVILOT_UXPLAY=/path/to/uxplay`。

## 3. 動かす

```bash
python3 tools/devilot.py airplay start
```

- 初回は「受信接続を許可しますか?」が出るので許可する
- iPhone のコントロールセンター > 画面ミラーリング > **Devilot**
- 窓は出ない。映像は `out/frames/` に JPEG で 1 コマずつ書かれる

## Mac で違うところ

- Python は `python3`。Claude Code から使うときは、[`.mcp.json`](../.mcp.json) の `"command": "python"` を `"python3"` に変える
  (または venv を作って、その python を指す)
- `adb` は Android Studio の SDK か `brew install --cask android-platform-tools` で入れる
- 中継アプリの組み立ては `cd android && ./gradlew installDebug`
