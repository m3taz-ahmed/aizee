# Give the subject a thought

Pick a verb: notices, resists, tries to hide, gives up. A lamp can do this. Draw its decision, most committed pose and result as three silhouettes. Add the pose between them that explains how the weight moved.

## A deceptively heavy button

At 60 fps, try a character who expects a light press.

| Frame | What changes | What stays fixed |
|---|---|---|
| 0–11 | The viewer sees the cap, its travel and its backing plate | Hand on its support |
| 12–21 | Eyes find the cap. The head follows, finger lifts on an arc, elbow lags | Button |
| 25 | Finger pad makes contact | Cap barely moves |
| 26–37 | Wrist bends, shoulder rises, feet spread | Pad in cap space |
| 38–42 | Hips lower behind the force. A small intake of breath | Contact and planted feet |
| 43–47 | Weight arrives. The cap bottoms out. Land the main sound here | Backing plate |
| 48–57 | Elbow and sleeve overshoot | Finger until release |
| 58–82 | Eyes check the result | Let the joke sit |

Try a smug version. Keep contact and result fixed. Remove the failed push, approach later and turn the eyes away early. If the two performances feel the same, change the leading body part or the hold before touching the curves.

## Give weight a support

- For a still pose under gravity alone, project the center of mass onto the support polygon. A lean beyond it needs a step, a fall or another force. Pin a sliding hand in the moving object's coordinates throughout contact.
- Plot wrist, elbow and pelvis in screen space. Put the curved breakdown where the action turns. Offset successive **angles** along a tail or sleeve. Let the tip reverse last.
- Compress a soft body by a factor k along the force and scale the transverse axes by `1/√k` to preserve volume. Hold the contact plane. For hard material show strain in joints and supports.
- A moving hold needs one small decision. Keep a still brow on a spinning head or one hand gripping the prop. Check [contact and follow-through](simulation.md#hit-and-break) with the camera locked.

## Choose the smallest rig

| Need | Use |
|---|---|
| One hinge | [LayerTransform.about](../../../src/stage/layer/transform.blood) at the hinge. Layer angles are degrees. |
| Connected pieces | [rig_fk](../../../src/character/rig/bones.blood) composes bones parent first, radians from +X toward +Y. `ik_two_bone` takes root, target, two lengths and `TwoBoneOptions`. Choose the bend side; test full extension and a target at the shoulder. |
| A soft drawing | [PuppetMesh.bind](../../../src/character/rig/puppet.blood) fixes the triangles. Supply absolute targets or bone poses. [PuppetWarp.bind](../../../src/stage/puppet.blood) retains UVs. Call `Stage.layer_puppet` inside a layer. Cover the whole drawing: only the mesh survives deformation. |
| A take | [BVH import](../../../src/character/mesh/bvh.blood), [retargeting](../../../src/character/solve/retarget.blood), [foot planting](../../../src/character/solve/ground.blood), or `./scripts/bloodshot performance mocap` (version-1 takes at 10–120 fps, **0.25–120 s**, minimum `max(4, ceil(fps / 4) + 1)` frames). Preserve joint IDs and the neutral pose. Check units before smoothing local rotations. |
| Joints on a graphic | [Performer](../../../src/stage/performer.blood) projects metres, Y up, +Z forward, into stage points. A joint behind the eye returns `.None`. |
| A rigid face with inserts | [Ceramic](../../../src/sim/fracture/ceramic.blood) separates the shell, eyes and expression. Sample both shutter ends. |

## Eyes and speech

Match pupil spacing, lid shapes and profile at comparable focal lengths. Aim both eyes at one world target. Move the gaze first, then the head. Try a 2–3 frame close, 0–1 closed and 4–6 to reopen at 60 fps. Let the upper lid do more work.

Mark closures and stressed vowels against the actual take. M/B/P need lip contact; F/V need teeth near the lower lip. Carry a vowel across the middle of a word. The [viseme study](../../../src/character/rig/viseme.blood) maps timed English words to twelve shapes and a blink track. This makes one second of cues with the default 50 ms visual lead:

```blood
priv fn mouth() -> Vec<bloodshot.viseme.FaceCue> {
    let word = bloodshot.viseme.TimedWord { text: "press", start_s: 0.25, end_s: 0.72 }
    bloodshot.viseme.build_track([word], 1.0, 60, bloodshot.viseme.Options {})
}
```

Read by output frame for held mouths. Adjust against the recording. Play the body alone, the face alone, then both with sound. Check eye lines, planted soles and the very first frame of contact.
