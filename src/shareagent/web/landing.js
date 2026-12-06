const INSTALL = ["git clone https://github.com/16A9DA/shareagent.git", "cd shareagent", "python3 -m venv .venv", "source .venv/bin/activate", "pip install -r requirements.txt", "pip install .", "", "cd your-project", "shareagent claude"].join("\n");

async function copy(button, text) {
  try {
    await navigator.clipboard.writeText(text);
    button.textContent = "Copied";
  } catch {
    button.textContent = "Press ⌘C";
  }
  setTimeout(() => { button.textContent = "Copy"; }, 1600);
}

for (const button of document.querySelectorAll(".copy")) {
  button.addEventListener("click", () => {
    copy(button, button.dataset.copy ?? INSTALL);
  });
}
