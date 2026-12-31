# Outfit Atelier

[日本語](README.md) · [How it works](#how-it-works) · [Try the demo](#try-the-demo) · [License](#license)

A project for making editable outfits in Blender with Codex or Claude Code. Register an avatar once, save body variants and keep the fitting history of each garment. The local studio has a Japanese interface. You can give your instructions in English.

**One female and one male body, both below the neck, are included.** They have shape sliders (27 for the female body, 32 for the male one) and bones down to the fingers. You can also register a model of your own, or try the studio with a mannequin and a dress that are made on the spot.

![The steps: register, set the shape, describe the outfit, the AI sews it, look and keep it](showcase/guide/flow.en.webp)

## Open the studio

1. Download `Outfit-Atelier.zip` from [Releases](https://github.com/towa-aidev/outfit-atelier/releases) and extract it to a writable folder. The bundled bodies are inside. You can also clone this repository or use Code → Download ZIP. Keep the folder path short on Windows so Blender can write its working files. You need Node.js 22 or later and, for 3D work, Blender 5.2. Tested on Windows with Blender 5.2.2 LTS.
2. Open the directory containing `AGENTS.md` and `atelier.mjs` as a project in Codex or Claude Code.
3. Start a session and send **“Open the outfit studio.”** Click the local link. Use the same project to resume later.

Then go to step 1 of [How it works](#how-it-works). You can start with the bundled body or with your own. To look around first, choose **サンプルを開く** and try the mannequin.

No plugin, global skill installation, npm dependencies or separate API key are required. The starter checks the default Windows and macOS Blender locations and the system path. You can also set `BLENDER` to the application's executable before launching.

## How it works

The pictures show the sample mannequin and dress. The studio itself is in Japanese, so each picture explains the buttons in English. Click a picture to enlarge it.

### 1. Register a character

Use the bundled body or your own. Only this step differs. From step 2 on, both work the same way.

| | A. Bundled body | B. Your own body |
| --- | --- | --- |
| Good for | Trying it right away | Dressing a character you already have |
| You need | Nothing | One model file |
| Body shape | 27 sliders | The model's shape keys become sliders. Without any, ask for changes with drawings or text |
| Pose check | Uses the bones inside | Uses the model's bones, which need certain names. Without bones, stand-in bones are used |
| Sharing an outfit with the body in it | Include the body's MIT notice | Follow the terms of your model |

#### A. Use the bundled body

Both bodies end at the neck. The female one is selected from the start, so just type a name and register. For a male character pick **男性用素体**. Its sliders 筋肉量 (muscle) and 太り具合 (fat) go from slim to muscular to heavy.

![Registering with the bundled body. 1 type a name, 2 pick the female base, 3 press the register button](showcase/guide/1a-bundled.en.webp)

#### B. Use your own body

Prepare the one character to dress as a single `.blend`, `.glb`, `.fbx` or `.gltf` file.

- It may have a head and hair, or start below the neck. With a head, collars and shoulders are also checked against the hair.
- Embed the textures in the file if the model uses any.
- Use `.blend` to keep shape sliders. Shape keys and the corrections linked to them are read.
- If the model has bones, the pose check needs certain bone names such as `upperArm.L` and stops without them. They are listed under [骨と動き](bodies/README.md#骨と動き). The stand-in bones for a model without any sit at the joints of the bundled body, so they are off on a different build.

Press **素体を追加** (add a body) on the registration screen.

![Registering your own body. 1 name it for the list, 2 choose a model file, 3 add and select it](showcase/guide/1b-own.en.webp)

- The body stays in the list for other characters. The × button only takes it off the list. Your file and registered characters and outfits stay. Added bodies are private to the project and excluded from both release ZIPs.
- To use a file once without adding it to the list, choose **今回だけ使う** instead.

### 2. Set the body shape

Drag a slider and the 3D view follows at once. Save the shape you like as a new version. The original stays.

![Body screen. 1 drag the sliders, 2 save the adjusted version](showcase/guide/2-body.en.webp)

![The mannequin changes shape as the shoulder, waist and hip sliders move](showcase/guide/body-live.webp)

### 3. Describe the outfit

Choose text or pictures and say what you want: length, colors, trims.

![New outfit screen. 1 choose text or pictures, 2 describe the outfit, 3 create the request](showcase/guide/3-describe.en.webp)

### 4. Hand it to Codex or Claude Code

Copy the request into a Codex or Claude Code chat opened in this folder. The AI then measures, models, fits and photographs the outfit.

![Request screen. 1 copy the request text, 2 paste it into Codex or Claude Code and send it, 3 progress appears in the studio](showcase/guide/4-codex.en.webp)

### 5. Look and keep

See the result from every side, then keep it or ask for changes. Save the files here and open them in Blender.

![Review screen. 1 switch between the views, 2 keep it or ask for changes, 3 save the files](showcase/guide/5-review.en.webp)

## Try the demo

Choose **サンプルを開く** to generate a mannequin and a teal pleated dress. Move a slider, save the adjusted version, then choose **この体型を使う** to activate it. When editing a garment you can fit it to the original body version or select a different one.

| Screen | Task |
| --- | --- |
| キャラ登録 | Register one avatar with or without a head. Use the character name at the top left to switch, add or archive characters. |
| ボディの調整 | Adjust relative shape keys and their linked corrections in the browser, or request a new body version from drawings or text. |
| 新規衣装 | Describe the design under テキストから or provide up to six pictures under 画像から. Optionally include an existing outfit. |
| 衣装一覧 | Browse accepted outfits or import your own dressed or clothing-only file. |
| 衣装の調整 | Choose the garment revision and body to fit. Describe what should change and what should stay. |
| 依頼履歴 | Reopen a request, inspect progress and results, retry or cancel a job. |

**Copy the request into the Codex or Claude Code session** using 依頼文をコピー. The project includes local modeling tools and the [agent guide](AGENTS.md). The AI reads the design, measures the chosen avatar and works on the outfit in Blender. The browser records the request and displays progress. You can also ask in the chat directly, for example “Make a wool coat for Maple with a high collar that clears her hair.”

Compare matching angles when available. Choose **採用** to keep a revision, **採用前にもう一度直す** to request more changes or **見送る** to set the candidate aside. Earlier versions stay in the project.

## Live preview and Mac handoff

Drag any supported slider or enter its value. **連動** marks sliders that also drive automatic corrections. Use **すべて** to show every editable control when groups are available. Search by name or choose **変更前を見る** to compare against the original without moving the camera. Select **再読込** to refresh a preview created with an earlier release.

Use **正面画像** (front) and **側面画像** (side) below the viewer to choose or drop one drawing for each direction. Either one works on its own. Use PNG, JPEG or WebP up to 32 MiB each. Drag the drawing, set **大きさ** (scale) and **不透明度** (opacity), and use **左右反転** to mirror a reversed profile. With the canvas focused, arrow keys move the drawing one pixel at a time. Hold Shift for ten pixels. On touch screens use one finger to move the drawing and two to zoom or pan the scene.

Press **位置合わせ完了** to finish aligning and adjust the body sliders. **正面** and **側面** switch drawings. Pan, zoom and upper-body framing keep them aligned. Rotation and other camera angles hide the drawing. Click its image button again to edit, replace (**差し替え**) or remove (**外す**) that drawing.

The studio saves drawings under `atelier-data/` for each body version. Wait for **保存済み** before closing. The same version restores placement, scale, mirroring, opacity and visibility across browsers and ports. A newly saved body inherits the drawings. Replacing or removing one leaves other versions and existing requests intact. To import drawings from an older release, use **以前の下絵を引き継ぐ** in the original browser and port on a version with no drawing history. If the old site data is gone, choose the files again.

To request a fit from either or both views, line up the shoulders and soles in each image, then select **下絵に合わせて自動調整を依頼**. Check the images and optionally state what to keep. The request includes the displayed set, including hidden drawings, with its current placement. If the sliders have changed, **調整版を保存して依頼を作る** saves a new starting version. Copy the request into Codex or Claude Code. The AI uses the front view for width and the side view for depth. Compare the outlines and four renders before adopting a result. Load the adopted body in Blender to resume editing with its reference images.

Regular written requests and clothing requests only use explicitly attached images. Drawings are excluded from Blend files, settings and exported HTML. In the offline HTML, drawings last only for the current page.

The viewer supports relative shape keys, vertex masks and chains of direct shape-key references using common math operations and constant, linear or Bézier F-curves. It never runs Python supplied by a model. Unsupported drivers, active rig deformations, modifiers and oversized data may require a Blender save. The corresponding controls are marked **保存時**.

Select **3DプレビューをHTMLで保存** to export the current view as a single file. Open it in a recent Safari, Chrome or Edge with WebGL 2 and DecompressionStream support. This also works offline without Blender or Node.js. The file includes the character name, geometry, morph data and current values. Keep it as private as the original model.

To bring your changes back, click **設定を保存** on the second computer. Use **設定を開く** for the same body in the studio and save a new version with **調整版を保存して確認**. The HTML never writes back to the source model.

## Checking clothes in motion

The bundled bodies have bones and weights. The pose check uses them, or the existing rig on a model of your own. Ask the AI to check the outfit in poses. It bends the body into 17 poses such as standing, walking, sitting and squatting, lists where the skin comes through and how far the cloth is stretched, and can write a Blender file that you scrub through on the timeline. An outfit with high heels is tested on raised heels. Cloth movement is not simulated. When you save a new shape in the studio, the joints move with it. See 骨の入った素体 in the [command guide](skills/outfit-atelier/references/run.md).

## Files and limits

- Use trusted, self-contained Blend, FBX, GLB or glTF files up to 1 GiB each. Base bodies work without textures. If your model uses images or buffers, embed them in the file. References can be PNG, JPEG or WebP up to 32 MiB each. A single avatar can have multiple meshes. Existing head, hair and accessories are included in fitting when present.
- Outfit jobs return `wear.blend`, `outfit.blend`, four PNG views, a `fit.json` surface intersection report, a `relief.json` record and a `topology.json` face report. Faults such as faces with five or more corners, loose points or edges shared by three faces stop the request until they are fixed or a reason is recorded. Textured fabrics such as knit, denim, leather and lace always come with a normal map (`Knit.png` and `Knit-Normal.png`, green up as in glTF). Smooth fabrics and metal record why they have none. Body requests return `body.blend` and four views. Static surface tests do not guarantee clearance in motion or detect full containment. Discuss rigging, animation, physics and VRM settings separately when needed.
- The browser connects to a local server bound to `127.0.0.1`. Imports, measurements, prompts and revisions are kept under `atelier-data/`. The AI you use reads the assets required by your request. Use material you are entitled to share with your chosen tools. Stop the studio before backing up the data folder. Never share a project folder you have worked in. Share this repository or a ZIP made with the command below.
- CLI controls include `node atelier.mjs start`, `status`, `list`, `stop` and `help`. Use `node atelier.mjs serve` to keep the server in the foreground. The [command guide](skills/outfit-atelier/references/run.md), [tailoring notes](skills/outfit-atelier/references/tailoring.md) and [retopology guide](skills/outfit-atelier/references/retopology.md) are in Japanese.

## Replacing the bundled body

`bodies/female/` and `bodies/male/` hold the bundled bodies. Place up to one self-contained model in each of `bodies/female/` and `bodies/male/`, then reload the page. Only populated choices appear. Run `node atelier.mjs bases` to list them or `node atelier.mjs register --name Maple --base female` to select one. Keep filenames stable across updates. Use `BaseBody_female.blend` and `BaseBody_male.blend`. Run `node atelier.mjs set-base-version female V2` to record a version for internal tracking in `metadata.json`. Replacing a model with different contents automatically invalidates the previous version metadata. The previous single-file layout directly under `bodies/` still works on its own. Each new character gets its own copy. Replacing the master never changes earlier characters, saved shapes or garments. See [the bundling guide](bodies/README.md) in Japanese.

Run `python tools/make-release.py --out-dir dist/release --with-body` to include each populated folder, with standardized names such as `bodies/female/BaseBody_female.blend` and optional `LICENSE.txt` files alongside the models or in `bodies/`. Check that the file and its embedded assets are safe to redistribute. Omit `--with-body` to build a model-free template. Git tracks `bodies/female/BaseBody_female.blend`, so take care not to commit a private model put in its place. Both builds exclude personal projects in `atelier-data/`.

For development, run `node tests/drivers.mjs test-output-drivers`, `node tests/workflow.mjs test-output-workflow --render` and `python tests/smoke.py --out-dir test-output-blender --render --body bodies/female/BaseBody_female.blend` in fresh output directories.

Run `python tests/release.py` to check the contents and licensing of both ZIP variants using a temporary test model. Build the standard ZIP with `python tools/make-release.py --out-dir dist/release`.

## License

The studio code, Blender scripts, tests, skill instructions, documentation, UI assets and [demo image](showcase/demo.webp) are available under the [MIT License](LICENSE). You may use, change, share and sell them. Keep the copyright and permission notices with copies or substantial portions. They come without any warranty.

- Both bundled bodies are also under the MIT License. They started from models generated with Tripo on a paid plan; their faces, sliders and bones were then made in Blender and with scripts. The first shapes and the skin pictures are AI-generated.
- **Outfits you make with Outfit Atelier are yours to use freely, commercially too. No credit is needed.** Terms of reference pictures, and of bodies or materials you add yourself, still apply.
- When you share the dressed version (`wear.blend`) with the bundled body in it, include its notice: `bodies/female/LICENSE.txt` or `bodies/male/LICENSE.txt`.
- Models, textures and drawings you add and your private project data are outside this license.
- Exported standalone HTML contains the viewer's code and the full MIT license, along with the model's geometry and deformation data. Check the model's redistribution terms before sharing it.
- See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for work used as a reference and for software you install separately.
- Blender is a trademark of the Blender Foundation. Outfit Atelier is not a Blender Foundation product and is neither affiliated with nor endorsed by it. Blender itself is not included. Review [Blender's license](https://www.blender.org/about/license/) if distributing a combined work.
