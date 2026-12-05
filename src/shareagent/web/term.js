// Output events carry base64 bytes; decoding to a Uint8Array keeps multi-byte
// characters intact even when a chunk boundary splits them.
export function createTerminal(element) {
  const term = new Terminal({ cols: 80, rows: 24, disableStdin: true, scrollback: 5000 });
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
  };
}
