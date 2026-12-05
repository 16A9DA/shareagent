const THEME = {
  background: "#0e1015",
  foreground: "#e6e8ee",
  cursor: "#e6e8ee",
  selectionBackground: "#232936",
  green: "#4ade80",
  red: "#f87171",
  yellow: "#fbbf24",
  blue: "#6ea8fe",
  brightBlack: "#8a93a6",
};
const FONT = '"JetBrains Mono", ui-monospace, "SF Mono", Menlo, Consolas, monospace';

// Output events carry base64 bytes; decoding to a Uint8Array keeps multi-byte
// characters intact even when a chunk boundary splits them.
export function createTerminal(element) {
  const term = new Terminal({
    cols: 80, rows: 24, disableStdin: true, scrollback: 5000,
    theme: THEME, fontFamily: FONT, fontSize: 13, lineHeight: 1.6, cursorBlink: false,
  });
  term.open(element);

  return {
    write(b64) {
      const bin = atob(b64);
      const bytes = new Uint8Array(bin.length);
      for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
      term.write(bytes);
    },
    resize(cols, rows) {
      if (term.cols !== cols || term.rows !== rows) term.resize(cols, rows);
    },
    scrollToBottom() {
      term.scrollToBottom();
    },
  };
}
