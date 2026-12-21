package io.github.drop0615.devilot.relay;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.util.AttributeSet;
import android.view.MotionEvent;
import android.view.View;

/**
 * 手で動かして確かめるためのタッチパッド。
 * 1 本指でなぞる = 移動、軽くタップ = 左クリック、2 本指で上下 = スクロール。
 */
public class TouchpadView extends View {

    public interface Sink {
        void move(int dx, int dy);
        void click();
        void scroll(int amount);
    }

    private static final long TAP_MS = 200;
    private static final float TAP_SLOP = 12f;

    private Sink sink;
    private float speed = 1.0f;

    private float lastX, lastY, downX, downY, restX, restY;
    private long downTime;
    private boolean twoFinger;
    private float scrollRest;

    private final Paint text = new Paint(Paint.ANTI_ALIAS_FLAG);

    public TouchpadView(Context c, AttributeSet a) {
        super(c, a);
        setBackgroundColor(Color.rgb(40, 44, 52));
        text.setColor(Color.rgb(150, 155, 165));
        text.setTextSize(40f);
        text.setTextAlign(Paint.Align.CENTER);
    }

    public void setSink(Sink sink) { this.sink = sink; }
    public void setSpeed(float speed) { this.speed = speed; }

    @Override
    protected void onDraw(Canvas canvas) {
        super.onDraw(canvas);
        float cx = getWidth() / 2f, cy = getHeight() / 2f;
        canvas.drawText("なぞる: 移動 / タップ: クリック", cx, cy - 24, text);
        canvas.drawText("2本指で上下: スクロール", cx, cy + 32, text);
    }

    @Override
    public boolean onTouchEvent(MotionEvent e) {
        if (sink == null) return true;
        switch (e.getActionMasked()) {
            case MotionEvent.ACTION_DOWN:
                lastX = downX = e.getX();
                lastY = downY = e.getY();
                downTime = e.getEventTime();
                twoFinger = false;
                restX = restY = scrollRest = 0;
                return true;
            case MotionEvent.ACTION_POINTER_DOWN:
                twoFinger = true;
                lastY = avgY(e);
                return true;
            case MotionEvent.ACTION_MOVE:
                if (twoFinger && e.getPointerCount() >= 2) {
                    float y = avgY(e);
                    scrollRest += (lastY - y) / 20f;
                    lastY = y;
                    int s = (int) scrollRest;
                    if (s != 0) { sink.scroll(s); scrollRest -= s; }
                } else if (!twoFinger) {
                    float fx = (e.getX() - lastX) * speed + restX;
                    float fy = (e.getY() - lastY) * speed + restY;
                    int dx = (int) fx, dy = (int) fy;
                    restX = fx - dx;
                    restY = fy - dy;
                    lastX = e.getX();
                    lastY = e.getY();
                    if (dx != 0 || dy != 0) sink.move(dx, dy);
                }
                return true;
            case MotionEvent.ACTION_UP:
                boolean shortTap = e.getEventTime() - downTime < TAP_MS
                        && Math.abs(e.getX() - downX) < TAP_SLOP
                        && Math.abs(e.getY() - downY) < TAP_SLOP;
                if (shortTap && !twoFinger) {
                    performClick();
                    sink.click();
                }
                return true;
            default:
                return true;
        }
    }

    @Override
    public boolean performClick() {
        return super.performClick();
    }

    private static float avgY(MotionEvent e) {
        float s = 0;
        for (int i = 0; i < e.getPointerCount(); i++) s += e.getY(i);
        return s / e.getPointerCount();
    }
}
