"""Devilot の MCP サーバー: Claude Code から実機 (iPhone / Android) を見て、押して、手順を流す。

  .mcp.json に登録してある。手で動かすなら: python tools/mcp_server.py   (stdio)

座標は「devilot_screenshot が返した画像の上の px」。Android の大きい画面は縮めて返すので、
サーバーの中で元の大きさに戻してから押す。
"""

import contextlib
import io
import os
import sys
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parent))
import devilot as d  # noqa: E402
import scenario as sc  # noqa: E402
from mcp.server.fastmcp import FastMCP, Image  # noqa: E402

mcp = FastMCP("devilot")

MAX_W = 608                    # 返す画像の幅の上限 (iPhone の AirPlay 映像と同じ)
_scale = {"iphone": 1.0, "android": 1.0}   # 返した画像 → 元の画面 の倍率


def _use(device):
    dev = (device or d.target()).lower()
    if dev not in ("iphone", "android"):
        raise ValueError("device は iphone か android")
    os.environ["DEVILOT_TARGET"] = dev
    return dev


@contextlib.contextmanager
def _quiet():
    """devilot の print は stdout へ出る。stdout は MCP の通り道なので、stderr へ逃がす。"""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        try:
            yield buf
        except SystemExit as e:  # devilot は困ると SystemExit を投げる
            raise RuntimeError(str(e)) from None
    sys.stderr.write(buf.getvalue())


@mcp.tool()
def devilot_screenshot(device: str = "") -> list:
    """実機の今の画面を撮る。device: "iphone" (AirPlay 映像) か "android" (adb)。空なら既定の端末。
    返す画像の座標が、devilot_tap などで使う座標になる。"""
    dev = _use(device)
    with _quiet():
        img = d.shot()
    h, w = img.shape[:2]
    k = min(1.0, MAX_W / w)
    _scale[dev] = 1 / k
    if k < 1.0:
        img = cv2.resize(img, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    ok, jpg = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 85])
    return [f"{dev}: {img.shape[1]}x{img.shape[0]} (元の画面 {w}x{h})", Image(data=jpg.tobytes(), format="jpeg")]


@mcp.tool()
def devilot_tap(x: float, y: float, device: str = "") -> str:
    """画面の (x, y) を押す。座標は直前の devilot_screenshot の画像の上の px。
    iPhone はマウスで狙うので 10 秒ほどかかる (位置合わせ済みであること)。"""
    dev = _use(device)
    k = _scale[dev]
    with _quiet() as log:
        d.tap(x * k, y * k)
    return f"{dev}: ({x:.0f}, {y:.0f}) を押した\n{log.getvalue()}".strip()


@mcp.tool()
def devilot_type(text: str, device: str = "") -> str:
    """文字を打つ (英数字と記号。日本語は不可)。先に入力欄を押しておく。
    iPhone では中継のキーボードをオンにしておく (devilot_relay_keyboard)。"""
    dev = _use(device)
    with _quiet():
        d.type_text(text)
    return f"{dev}: {len(text)} 文字打った"


@mcp.tool()
def devilot_key(key: str, device: str = "") -> str:
    """キーを押す。例: enter, esc, tab, backspace, up, cmd+l (iPhone), back / home (Android)。"""
    dev = _use(device)
    with _quiet():
        d.key(key)
    return f"{dev}: {key}"


@mcp.tool()
def devilot_open_url(url: str, device: str = "") -> str:
    """ブラウザで URL を開く。iPhone は Safari が前にあること (⌘L で URL 欄へ)。"""
    dev = _use(device)
    with _quiet():
        d.open_url(url)
    return f"{dev}: {url} を開いた"


@mcp.tool()
def devilot_run_scenario(path: str, device: str = "") -> str:
    """手順ファイル (YAML) を流す。path はプロジェクトからの相対パスでよい (例 scenarios/example-open-page.yaml)。
    結果: 成否・各手順の OK/NG・report.html の場所。"""
    dev = _use(device)
    p = Path(path)
    if not p.is_absolute():
        p = d.ROOT / p
    with _quiet() as log:
        ok = sc.run(p)
    return f"{dev}: {'成功' if ok else '失敗'}\n{log.getvalue()}"


@mcp.tool()
def devilot_relay_restart() -> str:
    """中継 (Android) と iPhone の Bluetooth がつながっていないとき、中継を起こし直す。"""
    with _quiet():
        ok = d.relay_restart()
    return "接続中" if ok else "つながりません。iPhone の Bluetooth がオンか確認してください"


@mcp.tool()
def devilot_relay_keyboard(on: bool) -> str:
    """iPhone の中継がキーボードも名乗るかを切り替える。既定はオフ (マウスだけ)。
    devilot_type / devilot_key / devilot_open_url を iPhone で使うときだけオンにする。
    オンの間は iPhone の画面キーボードが出ない。切り替えると数秒切れて、つながり直す。"""
    with _quiet():
        ok = d.relay_keyboard(on)
    mode = "マウス + キーボード" if on else "マウスのみ"
    return f"{mode} に切り替えました" + ("" if ok else "。ただ、まだつながっていません")


@mcp.tool()
def devilot_status() -> str:
    """今の設定と、つながり具合を返す。"""
    lines = [f"既定の端末: {d.target()}", f"iPhone の映像: {d.source()}"]
    try:
        lines.append("adb: " + " / ".join(l for l in d.adb("devices").splitlines()[1:] if l.strip()))
        lines.append("中継 (Bluetooth): " + ("接続中" if d.relay_connected()
                                             else "未接続か停止中 (devilot_relay_restart で起こし直す)")
                     + " / " + ("マウス + キーボード" if d.relay_keyboard() else "マウスのみ"))
    except Exception as e:
        lines.append(f"adb: エラー {e}")
    lines.append("UxPlay: " + ("動いている" if d.UXPLAY_PID.exists() else "止まっている"))
    lines.append("iPhone の位置合わせ: " + ("済み" if d.CALIB.exists() else "まだ (calibrate が必要)"))
    return "\n".join(lines)


if __name__ == "__main__":
    mcp.run()
