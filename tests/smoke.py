"""Run with the system Python from a checkout. No downloads or source models.

    python tests/smoke.py --out-dir test-output-01 --render
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "outfit-atelier" / "scripts"


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--blender", default=os.environ.get("BLENDER") or shutil.which("blender"))
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--body", type=Path, help="The bundled female body, to make every shape of garments.py too")
    parser.add_argument("--render", action="store_true")
    args = parser.parse_args()
    if not args.blender:
        parser.error("Set BLENDER or supply --blender.")
    root = args.out_dir.absolute()
    root.mkdir(parents=True, exist_ok=False)

    def run(script, *options, refused=False):
        path = script if isinstance(script, Path) else SCRIPTS / (script + ".py")
        cmd = [args.blender, "--background", "--factory-startup", "--disable-autoexec",
               "-noaudio", "--python-exit-code", "1", "--python", str(path),
               "--", *options]
        p = subprocess.run(cmd, cwd=root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           text=True, encoding="utf-8", errors="replace")
        if refused:
            require(p.returncode != 0 and "Choose a new output path" in p.stdout, p.stdout[-2000:])
        else:
            require(p.returncode == 0, p.stdout[-2400:])

    def read(file):
        return json.loads((root / file).read_text(encoding="utf-8"))

    def digest(file):
        return hashlib.sha256((root / file).read_bytes()).hexdigest()

    def check_fit(data):
        garments = data["garments"]
        require(len(garments) == 12 and data["triangle_pairs"] == 0, "Unexpected sample fit")
        for item in garments.values():
            require(item["active_uv"] and item["materials"] and not item["flat_uv_triangles"]
                    and not item["degenerate_triangles"], "Unexpected sample surface")
        return data["garment_triangles"]

    print("Checking body-only, single-mesh and multipart avatars...", flush=True)
    run(Path(__file__).resolve().with_name("avatar.py"))
    print("Checking relief pictures on right and wrong swatches...", flush=True)
    run(Path(__file__).resolve().with_name("relief.py"))
    swatches = "relief fixtures/right.blend"
    run("outfit", "relief", swatches, "--garment-group", "Outfit", "--report", "relief.json")
    seen = read("relief.json")
    require((seen["pictures"], seen["smooth"], seen["to_fix"]) == (1, 1, 0), "Relief of the swatches")
    print("Sewing, comparing with a sheet, finding crossings and bending a plain figure...", flush=True)
    run(Path(__file__).resolve().with_name("tailoring.py"))
    print("Standing on heels, bending from there, and taking the clothing from a body with bones...", flush=True)
    run(Path(__file__).resolve().with_name("stance.py"))
    print("Checking clothing from files with other unit scales...", flush=True)
    run(Path(__file__).resolve().with_name("units.py"))
    if args.body:
        run("rig", str(args.body.resolve()), "--heel", "32", "--platform", "24", "--out", "heels.blend")
        print("Making every garment shape on the given body...", flush=True)
        run(Path(__file__).resolve().with_name("garments.py"), str(args.body.resolve()), str(root / "shapes.blend"))
        run("outfit", "relief", "shapes.blend", "--garment-group", "Outfit", "--report", "shapes-relief.json")
        require(read("shapes-relief.json")["to_fix"] == 0, "Relief of the garment shapes")
    print("Making and measuring the bundled example...", flush=True)
    run("demo", "--out-dir", "new draft", *(["--render"] if args.render else []))
    src = "new draft/demo.blend"
    original = digest(src)
    n = check_fit(read("new draft/fit.json"))
    body = ["--body-group", "Mannequin"]
    outfit = ["--garment-group", "Outfit"]
    run("outfit", "inspect", src, "--report", "source.json")
    require(len(read("source.json")["objects"]) == 16, "Demo object count")
    run("outfit", "measure", src, "--body", "Form", "--out", "form.npz")
    require((root / "form.npz").stat().st_size > 1000, "Missing body measurements")
    run("outfit", "fit", src, *body, *outfit, "--report", "second.json")
    require(check_fit(read("second.json")) == n, "Saved geometry changed")
    before = digest("second.json")
    run("outfit", "fit", src, *body, *outfit, "--report", "second.json", refused=True)
    require(digest("second.json") == before, "A report was overwritten")
    run("outfit", "relief", src, *outfit, "--report", "smooth.json")
    seen = read("smooth.json")
    require((seen["materials"], seen["smooth"], seen["to_fix"]) == (5, 5, 0), "Relief of the sample")
    print("Counting faces and measuring drift from a source surface...", flush=True)
    run("outfit", "topology", src, *outfit, "--against", src, "--report", "same.json")
    same = read("same.json")
    require(same["triangles"] == same["source_triangles"] == n and same["objects"] == 12, "Face count")
    require(same["to_fix"] == same["to_look"] == 0, "Faulty faces in the sample")
    require(all(not p["ngons"] and not p["loose_vertices"] and not p["crowded_edges"]
                for p in same["parts"].values()), "Unexpected sample faces")
    require(max(same["drift_mm"][k]["max"] for k in ("added", "lost")) < .01, "Drift from itself")
    # A part of the outfit lies on it, while the rest of the outfit is missing from that part.
    run("outfit", "topology", src, "--garment-group", "Belt", "--against", src,
        "--against-group", "Outfit", "--report", "part.json")
    part = read("part.json")["drift_mm"]
    require(part["added"]["max"] < .01 and part["lost"]["max"] > 50, "Missing surfaces were not reported")
    print("Exporting and reopening the dressed and isolated versions...", flush=True)
    run("outfit", "export", src, *body, *outfit, "--out-dir", "copies",
        "--stem", "Dress", "--formats", "blend", "fbx", "glb")
    checks = read("copies/readback.json")
    require(len(checks["outputs"]) == 6 and not checks["differences"], "Export readback")
    for name, out in checks["outputs"].items():
        require(out["contacts"] == 0 and out["triangles"] == n and out["garments"] == 12
                and not out["uv_missing"] and not out["no_material"], name)
    require(checks["outputs"]["Dress.blend"]["body_preserved"], "Changed body in Blend")
    # Normal maps must survive every format. The swatches stand beside the mannequin, away from it.
    run(Path(__file__).resolve().with_name("relief.py"), "--beside", src)
    run("outfit", "export", "knit.blend", "--body-group", "Mannequin", "--garment-group", "Swatches",
        "--out-dir", "knitted", "--stem", "Knit", "--formats", "blend", "fbx", "glb")
    knitted = read("knitted/readback.json")
    require(not knitted["differences"] and all(x["relief_pictures"] == 1 for x in knitted["outputs"].values()),
            "A normal map was lost in an export")
    run("outfit", "topology", "copies/Dress-Outfit.blend", "--report", "standalone.json")
    require(read("standalone.json")["triangles"] == n, "Standalone face count")
    for ext in ("blend", "fbx", "glb"):
        path = "copies/Dress-Outfit." + ext
        report = "refit-" + ext + ".json"
        run("outfit", "fit", src, "--visible-avatar", *body, "--wardrobe", path,
            *(outfit if ext == "blend" else []), "--report", report)
        require(check_fit(read(report)) == n, "Refit failed: " + ext)
        require(set(read(report)["body"]) == set(read("second.json")["body"]), "Unexpected wearer")
    if args.render:
        print("Checking the visible avatar before and after fitting...", flush=True)
        ref = "avatar fixtures/variants.blend"
        for name, selection in [("before", []), ("after", ["--garment-group", "Coat"])]:
            run("lookbook", ref, "--visible-avatar", "--body-group", "A", *selection,
                "--out-dir", name, "--size", "144", "144", "--samples", "2",
                "--angles", "0", "--target-mm", "95", "0", "1390", "--span-mm", "240")
        require(digest("before/01-front.png") != digest("after/01-front.png"), "Missing coat")
        print("Checking an alternate look and four camera angles...", flush=True)
        run("lookbook", src, *body, *outfit, "--hide", "Belt", "--out-dir", "views",
            "--size", "256", "320", "--samples", "2")
        images = sorted((root / "views").glob("*.png"))
        require(len(images) == 4 and (root / "new draft/preview.png").is_file(), "Missing views")
        require(len({digest(path) for path in images}) == 4, "Duplicate views")
    require(original == digest(src), "The source file changed")
    print(f"OK: 12 clothing meshes, {n} triangles, 6 round trips, 3 refits. Output: {root}")


if __name__ == "__main__":
    main()
