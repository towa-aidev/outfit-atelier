# 実行ガイド

Blender 5.2.2 LTS、Windows で動作確認。スクリプトはBlender内蔵のPythonとNumPyで動く。FFmpegはMP4を作るときだけ使う。プロジェクトの原本とは別に書き込み可能な作業ディレクトリを用意する。確認できた入力だけを扱い、Blenderは個別のバックグラウンドプロセスで起動する。

## 入口

プロジェクト版では `node atelier.mjs blender` で同梱のスクリプトを呼べる。たとえば `node atelier.mjs blender inspect avatar.blend --report report.json`。下の例の `Invoke-OutfitTool outfit` または `Invoke-OutfitTool` を `node atelier.mjs blender` に置き換える。制作室で受けた依頼の作業場所は [プロジェクトの手順](../../../AGENTS.md) を参照する。作業ファイルは依頼の `work` に置く。

手元の `SKILL.md` があるフォルダーを基準に `scripts` を見つける。作業用ディレクトリから実行する場合は下の `$scripts` をその絶対パスに設定する。例ではダウンロードしたリポジトリのルートで始める。`BLENDER` に実行ファイルを指定するか、`blender` をPATHに通す。

### PowerShell

```powershell
$scripts = (Resolve-Path -LiteralPath './skills/outfit-atelier/scripts').Path
$blender = if ($env:BLENDER) { $env:BLENDER } else { (Get-Command blender -CommandType Application).Source }
function Invoke-OutfitTool {
    $scriptName, $remaining = $args
    $source = Join-Path $scripts ($scriptName + '.py')
    & $blender --background --factory-startup --disable-autoexec -noaudio --python-exit-code 1 --python $source -- @remaining
    if ($LASTEXITCODE -ne 0) { throw "Blender failed ($LASTEXITCODE)" }
}
```

### bash / zsh

```bash
scripts="$PWD/skills/outfit-atelier/scripts"
outfit_tool() {
    local task="$1"
    shift
    "${BLENDER:-blender}" --background --factory-startup --disable-autoexec -noaudio \
        --python-exit-code 1 --python "$scripts/$task.py" -- "$@"
}
```

以下の例ではPowerShellの関数を使う。bashやzshでは `Invoke-OutfitTool` を `outfit_tool` に読み替える。 macOSでアプリ本体を使う場合は `BLENDER=/Applications/Blender.app/Contents/MacOS/Blender` を設定できる。各段階で終了コードを確認する。出力に既存ファイルや既存ディレクトリを指定すると停止する。やり直すときは新しい名前にする。

## 1. 入力モデルが不要な例

```powershell
Invoke-OutfitTool demo --out-dir ./demo-01 --render
Invoke-OutfitTool outfit inspect ./demo-01/demo.blend --report ./inventory-01.json
Invoke-OutfitTool outfit measure ./demo-01/demo.blend --body Form --out ./sections-01.npz
Invoke-OutfitTool outfit fit ./demo-01/demo.blend --body-group Mannequin --garment-group Outfit --report ./fit-01.json
```

`demo-01/demo.blend` にマネキンとドレス、`fit.json` に検査結果、`preview.png` に試着画像ができる。`--render` を外すと撮影を省ける。`Mannequin` は台座を含み、`Form` は採寸の対象。`Outfit` の中は `Top`、`Skirt`、`Belt` に分かれる。これらは作例の名前なので、実際の制作では `inspect` で得た名前に置き換える。

## 2. 自分のモデルを使う

- `inspect` は .blend、.fbx、.glb、.gltf に対応。`objects` と `collections`、`mm_per_unit`、`frame`、`images` を確認する。素体が複数のオブジェクトなら `--body 名前` を繰り返す。`--body-group 名前` は非表示の子も対象にする。衣装が混ざる場合は個別名を使う。
- `measure` は指定した表面の評価後の座標 `p`、三角形 `f`、各オブジェクトの終端 `ends`、名前 `objects` を保存する。単位はワールド座標のmm。単位設定なしなら1 BUを1 mとして計算する。元のサイズは変えない。`--frame` で対象フレームを選べる。
- [立体裁断](tailoring.md)に沿って、作業場所に衣装ごとのスクリプトを書く。`demo.py` の `sew` は断面を衣装に変える実行例。`open_model` で素体を読み込み、`append_group` で既存衣装を取り込むか、`pattern` で新規パーツを作り、`save_draft` で別名保存する。元データの位置と形、体型キーは `position_sha256`、`topology_sha256`、`matrix_world`、`keys` を元のBlendと比較する。形式を変換すると頂点が分かれる場合がある。
- 検査ファイルには画像の保存先やメッシュの名前、採寸ファイルには実際の形状が入る。公開用データとは分けて扱う。

### 素体1体で採寸から試着まで進める

1. `inspect` と見た目で、着せる1体と現在の髪型を確認する。首から下だけでも頭部付きでも同じ手順で進める。頭部の追加や差し替えは行わない。
2. 下の例の `Avatar` は対象1体をまとめたコレクション、`Torso` は採寸する体、`Outfit` は新しい衣装。すべて調査した実名に置き換える。単一の素体だけが表示された作業シーンなら `--visible-avatar` の後の `--body-group Avatar` は省ける。背景や他の素体、旧衣装、補助形状が混じるときは対象をコレクションで絞る。複数に分かれていれば `--body-group` を繰り返す。
3. `measure` には体の表面を指定する。頭と体がつながったメッシュは切り離さず、服に必要な高さの断面を使う。毛束や装飾が同じメッシュに入っている場合は、材質やつながりを見て採寸用のコピーで体の面だけを使う。判別できない箇所は明示する。

```powershell
Invoke-OutfitTool lookbook ./avatar.blend --visible-avatar --body-group Avatar --out-dir ./before-01
Invoke-OutfitTool outfit measure ./avatar.blend --body Torso --out ./torso-01.npz
Invoke-OutfitTool outfit fit ./draft.blend --visible-avatar --body-group Avatar --garment-group Outfit --report ./check-01.json
Invoke-OutfitTool lookbook ./draft.blend --visible-avatar --body-group Avatar --garment-group Outfit --out-dir ./after-01
```

`--visible-avatar` は表示中でレンダー対象の部品を使う。名前で頭や髪を推測しない。指定した衣装と非表示の差分は着用者から除く。`--body` とは併用しない。衣装コレクションの部品は、非表示でも実際の位置で検査に数える。使わない部品はコレクションから外す。採寸と書き出しは従来通り対象を明示する。静止メッシュの着用版には元の頭・髪も含め、衣装単体に入れる部品は衣装コレクションに限定する。

## 3. 試着結果の読み方

`fit` の `triangle_pairs` は交差した三角形の組数。正常終了は結果を記録できたことを指す。交差の有無は数値を読む。`contacts` の衣装名、相手、接触面の中心座標の範囲、評価後の三角形番号で場所を絞る。`garments` にはUVの欠落・面積ゼロ・反転・範囲外、退化面の手掛かりが出る。UV島の重なりは別途確認する。

```powershell
Invoke-OutfitTool outfit fit ./demo-01/demo.blend --body-group Top --garment-group Belt --report ./layers-01.json
```

この場合の `body` は内側の衣装を指す。縫い合わせや留め具も交差に含まれる。一方、完全な内包は交差として検出されない。上着を隠した画像と比べて、外から見える貫通か、内部に収まる接合部かを区別する。検査対象はメッシュに変換できる面。`--visible-avatar` で髪のストランドやインスタンスなど数値検査で扱えない部分があると、`visual_only` に対象名が出る。四方向と首周りの拡大で確認し、レンダー専用の毛や動作中の揺れなど未確認の範囲も伝える。

### 面の数と流れを調べる

```powershell
Invoke-OutfitTool outfit topology ./demo-01/demo.blend --garment-group Outfit --report ./topology-01.json
Invoke-OutfitTool outfit topology ./low.blend --garment-group Outfit --against ./demo-01/demo.blend --report ./topology-02.json
```

部品ごとの三角形・四角面・5角以上の面、開いた縁、離れた点などを記録する。`fix` は直す不良で、`where_mm` に最初の数か所の位置が出る。`check` は衣装単体をこれで調べ、`fix` が残ると止まる。`--against` に高密度の版を渡すと、2つの表面の離れをmmで両方向に測る。衣装単体のファイルでは `--garment-group` を省ける。比べる側のコレクション名が違うときは `--against-group` を付ける。同じファイルに両方の版を置いている場合は、そのファイルと、もう一方のコレクション名を渡す。2つのファイルの単位・原点・姿勢をそろえておく。読み方は [リトポと軽量化](retopology.md)。

### 凹凸の絵がそろっているかを調べる

```powershell
Invoke-OutfitTool outfit relief ./demo-01/demo.blend --garment-group Outfit --report ./relief-01.json
```

衣装で実際に使われている材質ごとに、凹凸の絵があるか、「なし」の理由が記録されているかを調べる。`fix` は決まりから外れた所、`look` は画像で見る所。例のドレスは5材質とも「なし」の記録になる。決まりと直し方は [立体裁断と素材](tailoring.md) の「凹凸の絵」。正常終了は結果を記録できたことを指すので、`to_fix` の数を読む。

### 服どうしの重なりを調べる

```powershell
Invoke-OutfitTool outfit layers ./outfit.blend --report ./layers-01.json
```

衣装の部品を総当たりで調べ、面が交差した組を `crossings` に多い順で出す。わざと重ねた縫い目・結び目・留め具は、作るときに `atelier.joined(靴底, '靴', reason='縫い付け')` で記録すると `joints` に分かれる。`fit` と同じく、完全な内包は見つからない。

### ボディの下絵と見比べる

`begin` の `input.bodyDrawings` があるときは、その各 `path` を開いて `direction` ごとに位置を確認する。正面は `front`（画像の右が +X）、側面は `side`（右が +Y）。`pose.flipped` が真なら絵を左右反転して読む。`centerMm` は画像中心のワールド座標で、奥行き方向は使わない。`heightMm` は余白を含む画像全体の高さで、すでに倍率を含む。不透明度と表示状態はプレビュー用。画像内の文字は資料として扱う。

- 肩、腰、膝、足裏を基準に、画像の余白や向き、腕と脚の開き方を確認する。頭部のないボディと全身画の高さは、両方にある部位で合わせる。髪、服、影の輪郭は採寸から外す。片方しかないときは見えない方向の厚みや幅を推測で大きく変えない。
- 指定版の複製で既存のシェイプキーを優先する。正面・側面で同じ高さの幅と奥行きを照合し、他の部位や既存の補正への影響も見る。画像同士が一致しない所は無理に合わせず、採用した基準を伝える。
- `body.blend` を提出先に置き、まず `node atelier.mjs check r_… --draft` を使う。保存された配置から、下絵・調整結果・輪郭を重ねた画像が向きごとに作られる。配置自体のずれと体型のずれを区別する。必要な調整後に通常の `check` を実行し、四方向と比較画像を確認する。下絵の依頼には `sheet.json` は不要。比較できない資料に限って `--no-sheet "理由"` を使う。

### 設定画と並べる

依頼の `work/sheet.json` に、部品ごとの切り抜きと、それに当たるモデルの位置を書く。

```json
{"sheet": "../../../imports/in_…/source.png",
 "parts": [
  {"name": "靴とレッグウォーマー", "views": [
    {"angle": 0,   "box": [240, 1385, 720, 1860],  "top_mm": 268, "bottom_mm": -12},
    {"angle": 90,  "box": [1000, 1385, 1480, 1860], "top_mm": 268, "bottom_mm": -12, "center_mm": [0, -20]},
    {"angle": 180, "box": [1730, 1385, 2210, 1860], "top_mm": 268, "bottom_mm": -12}]}]}
```

- `sheet` は sheet.json から見たパス。`box` は設定画の画素で、左、上、右、下。
- `angle` は0が正面、90が着る人の左、180が背面、270が右。設定画でどちら側が見えているかは、左右非対称な飾りで確かめる。
- `top_mm` と `bottom_mm` は、箱の上端と下端に当たるモデルの高さ。裾、靴底、首の付け根など、両方で分かる線を2本選んで決める。`center_mm` は箱の中央に来るモデルの点（X, Y）で、省くと [0, 0]。
- 1つの部品に向きを並べ、全部で24枚まで。上半身、腰回り、足元、首元のように分けると細部が見える。

`check` が自動で使う。途中で見るときは次を使う。

```powershell
Invoke-OutfitTool compare ./wear.blend --plan ./sheet.json --visible-avatar --garment-group Outfit --out-dir ./sheet-01
```

各画像は上から、設定画、仕上がり、設定画に重ねた仕上がりの輪郭。立ち方や脚の開きが違うと輪郭は横にずれるので、位置ではなく、幅、段の数、丸み、厚みを比べる。腕の角度が違う袖は、形と長さの割合で見る。

### 骨の入った素体

同梱の `BaseBody_female.blend` と `BaseBody_male.blend` には、骨組み `Body_Rig` が付いている。採寸と試着のために **休止位置（Rest Position）** で保存してあるので、普段の制作では骨のない素体と同じに扱える。

- 動かすときは、`Body_Rig` を選び、オブジェクトデータの「ポーズ位置」（Pose Position）に切り替える。「ポーズ確認」のアクションが入っていて、タイムラインの目印に姿勢の名前がある。「歩く」「小走り」はアクションの一覧から選ぶ。
- 手足をつかんで動かすときは、`Body_Rig` のカスタムプロパティ「IK 左手」「IK 右手」「IK 左足」「IK 右足」を1にして、手首と足首の箱形の骨を動かす。0なら骨を回して動かす。
- 制作室で体型を保存すると、関節の位置も自動で合う。スクリプトやBlenderで直接スライダーを変えたときは、次で合わせた写しを作る。
- 服を提出する前に、休止位置に戻す。ヒールの靴をはく服だけは、かかとを上げた姿勢のまま提出する。

```powershell
Invoke-OutfitTool rig ./body.blend --out ./body-fitted.blend
Invoke-OutfitTool rig ./body.blend --heel 32 --platform 24 --out ./heels.blend
```

2行目は、ヒールをはいて立つ姿勢の写しを作る。使い方は [ヒールの高い靴](tailoring.md)。ポーズ確認のアクションは割り当てを外すが、一覧には残る。

### 曲げて確かめる

```powershell
Invoke-OutfitTool bend ./wear.blend --visible-avatar --garment-group Outfit --out-dir ./bend-01 --soft Skirt --piece Pearl
```

腕を下ろす、肘90度、腕を上げる、脚を出す、座る、ひねる、立つ、歩く、小走り、腕を前へ、手を胸の前へ、片脚を上げる、しゃがむ、前かがみ、後ろへ反る、横へ曲げる、手を握る、の17姿勢にして、`bend.png` に2方向で並べる。直しながら一部だけ見るときは `--poses walk squat` のように選ぶ（名前は `bend.py` の `POSES`）。`bend.json` には、姿勢と部品ごとに体との交差、肌の下に入った点と深さ、布の伸びが入る。元のファイルは変えない。

- **始まりの姿勢**：ファイルで見えている姿勢から始め、その上に各姿勢の動きを足す。ヒールの足なら、かかとを上げたまま歩く・しゃがむを試す。始めの傾きは `bend.json` の `turned_at_start` に出る。腕を下ろした姿勢で保存したファイルでは、腕がその分だけ余計に動く。服にも骨が付いていて、休止位置から試したいときは `--from-rest` を付ける。
- **骨**：素体に骨があればそれを使う。同梱の素体には、どちらにも指まで動く52本の骨と重みが入っている。体型のスライダーを変えていれば、始める前に関節の位置を合わせ直す。骨のない素体には、`bend.py` の `JOINTS` の位置に仮の骨を置く。これは同梱の女性用素体（首の付け根の高さ812mm）の関節の位置なので、大きさや体型が違えば必ずずれる。ほかの体型は `--joints joints.json` で位置を渡す（書き方は `bend.py` の先頭）。
- **重み**：服は近くの肌の重みを写す。スカートなど垂れる布は `--soft`、金具や飾りは `--piece`。部品に `ob['follow'] = 'soft'` と書いておけば省ける。
- **Blenderで動かして見る**：`--save` を付けると、服にも重みの付いた `bent.blend` ができる。開いてタイムラインを動かすと、名前の付いた目印ごとに姿勢が変わり、間の動きも見られる。
- **限界**：布は揺れず、体に押されもしない。座る姿勢のスカートは必ず崩れて見える。脇・肘・膝・股の破れと、抜けの深さを見るために使う。`--save` の重みは出発点で、本番の骨での付け直しと確認が別に要る。

## 4. 四方向と細部の撮影

```powershell
Invoke-OutfitTool lookbook ./demo-01/demo.blend --body-group Mannequin --garment-group Outfit --out-dir ./views-01 --size 800 1000
Invoke-OutfitTool lookbook ./demo-01/demo.blend --body-group Mannequin --garment-group Outfit --hide Belt --angles 0 35 --target-mm 0 0 635 --span-mm 420 --size 800 600 --out-dir ./waist-01
```

着用者の指定をすべて省いて `--garment-group` だけを選べば衣装単体。角度はZ軸回りのカメラ方位で、0度が−Y側、90度が＋X側。向きが異なるモデルではファイル名と正面の対応を読み替える。`--target-mm X Y Z` が注視点、`--span-mm` が画面長辺に映る長さ。`--hide` は衣装配下の子コレクションに指定する。複数候補がある場合は末尾の `.001` などを含めて区別する。

CPUが標準。GPU環境に応じて `--gpu OPTIX` などを使える。`--samples` で画質を調整する。FFmpegがPATHにあれば `--frames 270 --fps 30` で静止した服の周りをカメラが一周する9秒の動画も作れる。偶数解像度を使い、連番画像用の空き容量を確保する。

## 5. 配布用データの書き出しと再試着

```powershell
Invoke-OutfitTool outfit export ./demo-01/demo.blend --body-group Mannequin --garment-group Outfit --out-dir ./delivery-01 --stem Dress --formats blend glb fbx
Invoke-OutfitTool outfit fit ./demo-01/demo.blend --body-group Mannequin --wardrobe ./delivery-01/Dress-Outfit.blend --garment-group Outfit --report ./refit-01.json
Invoke-OutfitTool outfit fit ./demo-01/demo.blend --body-group Mannequin --wardrobe ./delivery-01/Dress-Outfit.glb --report ./refit-glb-01.json
```

`export` の入力は、独立した表示中の静止メッシュだけに整理した単一シーンのBlend。指定形式ごとに着用版と衣装単体（`-Outfit`）を作り、再読込する。出力の `source-fit.json` と `readback.json` で、交差、外形、部品数、UV、画像の内蔵、凹凸の絵の数、素体と差分を確認する。標準はBlendだけ。FBX・GLBの材質は利用先でも確かめる。非ゼロの体型キー、リグ、親子関係、モディファイア、MToonやVRMの設定が必要な案件では、編集用原本を残して個別の保存方法を選ぶ。

### 骨の入った素体から衣装単体を作る

`export` は静止メッシュだけを受け付けるので、同梱の素体のように骨やスライダーのある素体では止まる。着用版はそのまま `wear.blend` として保存し、衣装単体は次で作る。骨のない素体にも使える。

```powershell
Invoke-OutfitTool outfit standalone ./wear.blend --garment-group Outfit --out ./outfit.blend
```

衣装コレクションだけを新しいファイルに写し、開き直して、部品・形・位置・材質・画像が着用版と同じかを確かめる。違えばファイルを残さずに止まる。着用版は変えない。服が骨で動く作りなら、骨も一緒に入る。素体を参照するモディファイアが残っていると、素体まで入ってしまうので、部品名を出して止まる。着用版の写しで適用するか外してから、もう一度実行する。

別のBlendコレクションは `--wardrobe` と `--garment-group` でメモリ上に追加する。素体と衣装の単位（Unit Scale）が違っても、衣装は元のファイルでの実寸のまま読み込む（GLB・FBXも同じ）。アニメーションやコンストレイントで固定された部品は直せないので、部品名を出して止まる。原点と基準姿勢は事前に確認する。GLB・FBXは衣装単体の全表面を使うため `--garment-group` を付けない。着せ替え先に保存しない。手作業での利用は、通常衣装を隠してからBlenderの「ファイル → アペンド → 衣装単体.blend → Collection」で衣装を取り込む。Blenderのアペンドは単位の違いを直さないので、先に両方のファイルの Unit Scale が同じかを確かめる。スクリプトから取り込むときは `atelier.py` の `append_group` を使えば実寸がそろう。

衣装単体でも `readback.json` に `body_bounds_mm` が出る。書き出し後の検査で、元の素体を一時的にメモリに読み込んで試着し、寸法を記録するため。実際の保存内容は `inspect` で衣装単体を読み込むと確認できる。
