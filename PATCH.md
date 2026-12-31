# Optional craft-odf writer patch

[WordCraft issue #12686](https://github.com/storytold/wordcraft/issues/12686) describes a document that loses explicit formatting resets when saved. WordCraft's [pinned dependency](https://github.com/storytold/wordcraft/blob/698928a4827109dd1950440645dc412356da6c59/Cargo.lock#L2001-L2003) is the target of this patch.

The optional [preserve-style-off.patch](preserve-style-off.patch) updates the [character attribute writer](https://github.com/storytold/craft-libs/blob/c09cc994ba803972cbf7ae7f0c911035a6f43ce4/crates/odf/src/text/writer/props.rs#L8-L63). It preserves explicit visibility, outline, shadow and relief resets already present in the style object. Unspecified values stay unspecified. Embossed and engraved share one relief attribute. An enabled choice takes precedence over a disabled sibling.

| Child setting | Serialized reset |
|---|---|
| Show text under a hidden parent | `text:display="true"` |
| No outline | `style:text-outline="false"` |
| No shadow | `fo:text-shadow="none"` |
| No relief | `style:font-relief="none"` |

See the [ODF 1.3 schema](https://docs.oasis-open.org/office/OpenDocument/v1.3/OpenDocument-v1.3-part3-schema.html) and [RELAX NG grammar](https://docs.oasis-open.org/office/OpenDocument/v1.3/os/schemas/OpenDocument-v1.3-schema.rng).

Use a clean checkout of **craft-libs** at `c09cc994ba803972cbf7ae7f0c911035a6f43ce4`. Adjust the path below to point at this repository. The third command reverses the change.

```sh
git -c core.autocrlf=false apply --check ../style-inheritance-odt/preserve-style-off.patch
git -c core.autocrlf=false apply ../style-inheritance-odt/preserve-style-off.patch
git -c core.autocrlf=false apply --reverse ../style-inheritance-odt/preserve-style-off.patch
```

The patch works at serialization time. It cannot reconstruct an override stripped earlier during import, change the dependency version used by an existing editor, or recover settings from a document saved without those attributes. It leaves the upstream strike-through logic alone. The standalone writer has its own strike-through selection. Testing used isolated Rust branches and synthetic XML. No desktop editor or private document was used.

Upstream context is provided under the [MIT option](UPSTREAM-LICENSE) offered by craft-libs. Copyright (c) 2026 ArtCraft Team and the craft-libs contributors. Modifications by david99inlinz-ai, 2026.
