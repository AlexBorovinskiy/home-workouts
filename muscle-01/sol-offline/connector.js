// Run as a code-mode cell with an authorized GitHub connector and a writable scratch cwd.
// Source only by default. Set includeUI to true for the SEPARATE pinned editor UI template.
const includeUI = false
const repo = "AlexBorovinskiy/home-workouts"
const release = "nord/sol-offline-source"
const receiver = "muscle-01/sol-offline/receive.py"
const receiverHash = "4bee1392dfdc9df2bf1a8fce939dd3f9e50b5dfb2eced94adf487a7a4d9470c2"
const receiverBlob = "b2aa84ebe96038c987f475d9e69f09ef8fac2d37"

async function local(cmd) {
  const r = await tools.exec_command({cmd: "umask 077; set -e; " + cmd})
  if (r.exit_code !== 0) throw Error("Local verification failed: " + r.output.slice(-200))
  return r.output.trim()
}
const root = await local("mktemp -d ./sol-review-XXXXXXXX")
if (!/^\.\/sol-review-[a-zA-Z0-9]{8}$/.test(root)) throw Error("Unexpected workspace path")
await local("mkdir " + root + "/src")

async function readFile(ref, path, expected, dst, output=root) {
  const res = await tools.mcp__codex_apps__github_fetch_file({
    repository_full_name: repo, ref, path, encoding: "base64"
  })
  const item = res.structuredContent
  if (!item || item.git_lfs_pointer || item.sha !== expected[0]) throw Error("Wrong Git blob " + path)
  const raw = item.content.replace(/\s/g, "")
  if (!/^[a-zA-Z0-9+/]+={0,2}$/.test(raw) || !/^[0-9a-f]{64}$/.test(expected[2]))
    throw Error("Invalid response " + path)
  const script = [
    "import base64,hashlib,sys",
    "b=base64.b64decode(sys.argv[1], validate=True)",
    "if hashlib.sha256(b).hexdigest()!=sys.argv[2]: sys.exit(11)",
    "with open(sys.argv[3], 'xb') as f: f.write(b)"
  ].join("\n")
  await local("python3 -IB -c \"" + script + "\" " + raw + " " + expected[2] + " " + output + "/" + dst)
}

await readFile(release, receiver, [receiverBlob, 0, receiverHash], "receive.py")
await readFile(release, "muscle-01/sol-offline/checks.py",
  ["050c4a61edcd064ba8880eec96565be4cd30422e", 0, "2b8bc77efec133b42d0a08b312177f4cd3d210bb4ab375b1ef5463b8780ef789"],
  "checks.py")
const run = "cd " + root + " && python3 -IB receive.py "
const plan = JSON.parse(await local(run + "plan"))
if (plan.repo !== repo || plan.ref !== "57c44b301b6080ab7413e3b711d533a4f78e5877")
  throw Error("Unexpected source revision")
for (const [name, spec] of Object.entries(plan.sources)) {
  if (!/^[a-z_]+\.(py|js|css)$/.test(name)) throw Error("Unexpected source name")
  await readFile(plan.ref, plan.prefix + name, spec, "src/" + name)
}
let ui
if (includeUI) {
  ui = await local("mktemp -d ./sol-ui-XXXXXXXX")
  if (!/^\.\/sol-ui-[a-zA-Z0-9]{8}$/.test(ui)) throw Error("Unexpected UI workspace")
  await readFile(plan.ref, plan.prefix + "index.html", plan.separateUI["index.html"], "index.html", ui)
}
text(await local(run + "code --src src" + (ui ? " --ui ../" + ui + "/index.html" : "")))
text({code:root, separateUI:ui ? ui + "/index.html" : null})
