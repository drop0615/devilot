package io.github.drop0615.devilot.relay;

/** ASCII 文字 → HID キーコード (US 配列)。戻り値は {修飾キー, キーコード}。 */
final class KeyMap {
    static final int SHIFT = 0x02;

    static final int ENTER = 0x28;
    static final int ESC = 0x29;
    static final int BACKSPACE = 0x2A;
    static final int TAB = 0x2B;

    private KeyMap() {}

    static int[] forChar(char c) {
        if (c >= 'a' && c <= 'z') return new int[]{0, 0x04 + (c - 'a')};
        if (c >= 'A' && c <= 'Z') return new int[]{SHIFT, 0x04 + (c - 'A')};
        if (c >= '1' && c <= '9') return new int[]{0, 0x1E + (c - '1')};
        switch (c) {
            case '0': return new int[]{0, 0x27};
            case '\n': return new int[]{0, ENTER};
            case '\t': return new int[]{0, TAB};
            case ' ': return new int[]{0, 0x2C};
            case '-': return new int[]{0, 0x2D};
            case '_': return new int[]{SHIFT, 0x2D};
            case '=': return new int[]{0, 0x2E};
            case '+': return new int[]{SHIFT, 0x2E};
            case '[': return new int[]{0, 0x2F};
            case '{': return new int[]{SHIFT, 0x2F};
            case ']': return new int[]{0, 0x30};
            case '}': return new int[]{SHIFT, 0x30};
            case '\\': return new int[]{0, 0x31};
            case '|': return new int[]{SHIFT, 0x31};
            case ';': return new int[]{0, 0x33};
            case ':': return new int[]{SHIFT, 0x33};
            case '\'': return new int[]{0, 0x34};
            case '"': return new int[]{SHIFT, 0x34};
            case '`': return new int[]{0, 0x35};
            case '~': return new int[]{SHIFT, 0x35};
            case ',': return new int[]{0, 0x36};
            case '<': return new int[]{SHIFT, 0x36};
            case '.': return new int[]{0, 0x37};
            case '>': return new int[]{SHIFT, 0x37};
            case '/': return new int[]{0, 0x38};
            case '?': return new int[]{SHIFT, 0x38};
            case '!': return new int[]{SHIFT, 0x1E};
            case '@': return new int[]{SHIFT, 0x1F};
            case '#': return new int[]{SHIFT, 0x20};
            case '$': return new int[]{SHIFT, 0x21};
            case '%': return new int[]{SHIFT, 0x22};
            case '^': return new int[]{SHIFT, 0x23};
            case '&': return new int[]{SHIFT, 0x24};
            case '*': return new int[]{SHIFT, 0x25};
            case '(': return new int[]{SHIFT, 0x26};
            case ')': return new int[]{SHIFT, 0x27};
            default: return null;
        }
    }
}
