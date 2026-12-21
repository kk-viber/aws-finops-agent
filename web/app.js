{
const A = window.APP, AUTH = window.AUTH || {};
const $ = id => document.getElementById(id);
const PYODIDE = "https://cdn.jsdelivr.net/pyodide/v0.26.4/full/";
const SUPABASE = "https://cdn.jsdelivr.net/npm/@supabase/supabase-js@2.45.4/dist/umd/supabase.js";

document.title = A.title;
document.documentElement.style.setProperty("--app-accent", A.accent);
$("brand").textContent = A.title;
$("name").textContent = A.title;
$("pitch").textContent = A.pitch;
$("repo").href = A.repo;
$("foot").textContent = "Made by Krishna Kumar (Kk). Sample data is made up. The tool runs in your browser; your files are not uploaded.";

// Tabs, with the view kept in the address (#try) so it can be linked.
function view(name) {
  const tryIt = name === "try";
  $("v-sample").hidden = tryIt; $("v-try").hidden = !tryIt;
  $("t-sample").setAttribute("aria-pressed", !tryIt); $("t-try").setAttribute("aria-pressed", tryIt);
  if (location.hash !== (tryIt ? "#try" : "")) history.replaceState(null, "", tryIt ? "#try" : location.pathname);
}
$("t-sample").onclick = () => view("sample");
$("t-try").onclick = () => view("try");
view(location.hash === "#try" ? "try" : "sample");

// File inputs from the app config.
$("inputs").innerHTML = A.inputs.map(i =>
  `<label for="in-${i.id}">${i.label}</label><input type="file" id="in-${i.id}" accept="${i.accept || ".json"}" ${i.multiple ? "multiple" : ""}>` +
  `<div class="note">${i.help || ""}</div>`).join("");

// Accounts (optional).
let client = null, user = null;
const authOn = Boolean(AUTH.SUPABASE_URL && AUTH.SUPABASE_ANON_KEY);
function authMsg(text, err) { $("auth-msg").textContent = text; $("auth-msg").className = "msg" + (err ? " err" : ""); }
function refreshAuth() {
  $("auth-off").hidden = authOn;
  $("auth-form").hidden = !authOn || !!user;
  $("signed").hidden = !authOn || !user;
  $("email-shown").textContent = user ? user.email : "";
  $("who").textContent = user ? user.email : "";
  $("run").disabled = !ready || (authOn && !user);
  if (authOn && !user) $("run-msg").textContent = "Sign in to run the tool on your own files.";
}
function loadScript(src) {
  return new Promise((ok, fail) => { const s = document.createElement("script"); s.src = src; s.onload = ok; s.onerror = fail; document.head.appendChild(s); });
}
async function startAuth() {
  if (!authOn) return;
  await loadScript(SUPABASE);
  client = window.supabase.createClient(AUTH.SUPABASE_URL, AUTH.SUPABASE_ANON_KEY);
  const { data } = await client.auth.getSession();
  user = data.session ? data.session.user : null;
  client.auth.onAuthStateChange((_e, session) => { user = session ? session.user : null; refreshAuth(); });
  refreshAuth();
}
$("auth-form").addEventListener("submit", async e => {
  e.preventDefault();
  const { error } = await client.auth.signInWithPassword({ email: $("email").value, password: $("password").value });
  authMsg(error ? error.message : "Signed in.", !!error);
});
$("signup").addEventListener("click", async () => {
  if (!$("auth-form").reportValidity()) return;
  const { data, error } = await client.auth.signUp({
    email: $("email").value, password: $("password").value,
    options: { emailRedirectTo: location.origin + location.pathname + "#try" } });
  if (error) return authMsg(error.message, true);
  authMsg(data.session ? "Account created. You're signed in." : "Check your email to confirm your account, then sign in.");
});
$("signout").addEventListener("click", async () => { await client.auth.signOut(); authMsg("Signed out."); });

// Python in the browser.
let py = null, ready = false;
async function startPython() {
  $("run-msg").textContent = "Loading Python in your browser…";
  await loadScript(PYODIDE + "pyodide.js");
  py = await loadPyodide({ indexURL: PYODIDE });
  const manifest = await (await fetch("py/manifest.json")).json();
  for (const path of manifest) {
    const text = await (await fetch("py/" + path)).text();
    const dir = "/app/" + path.split("/").slice(0, -1).join("/");
    py.FS.mkdirTree(dir);
    py.FS.writeFile("/app/" + path, text);
  }
  py.runPython("import sys; sys.path.insert(0, '/app')");
  ready = true;
  $("run-msg").textContent = "Ready. Pick your files and press Run.";
  refreshAuth();
}

async function readFiles(input) {
  return Promise.all([...input.files].map(async f => [f.name, await f.text()]));
}
$("run").addEventListener("click", async () => {
  try {
    const files = {};
    for (const i of A.inputs) {
      files[i.id] = await readFiles($("in-" + i.id));
      if (i.required && !files[i.id].length) { $("run-msg").textContent = `Choose a file for “${i.label}”.`; return; }
    }
    $("run").disabled = true;
    $("run-msg").textContent = "Running…";
    py.globals.set("files_json", JSON.stringify(files));
    const html = py.runPython(`import json\nfrom ${A.module} import ${A.entry}\n${A.entry}(json.loads(files_json))`);
    const frame = $("result");
    frame.srcdoc = html;
    frame.hidden = false;
    $("run-msg").textContent = "Done. Your results are below.";
    frame.scrollIntoView({ block: "start" });
  } catch (err) {
    $("run-msg").textContent = "That didn't work: " + String(err.message || err).split("\n").filter(Boolean).slice(-1)[0];
  } finally {
    refreshAuth();
  }
});

refreshAuth();
startAuth().catch(e => authMsg("Sign-in couldn't load: " + e.message, true));
startPython().catch(e => { $("run-msg").textContent = "Python couldn't load: " + e.message; });
}
