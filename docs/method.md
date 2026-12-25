# How layercount works

A tracer that walks along a sheet from the seed can't see that it has taken a wrong step. Where two sheets touch, the surface prediction grows them
together, the tracer climbs onto the neighbour, and what comes after that is often on the wrong sheet too. layercount looks at the whole stack of sheets instead:

![A cut through the scan: every predicted face has the colour of its sheet](layers.png)

*A cut straight down through 9 mm of PHerc. 0139, flattened along the sheet that was clicked (white); heights are doubled. Every papyrus face that
the prediction shows has been given a number, one colour each.*

1. **Straighten a slab.** Along what is known of the sheet so far (at first a disc of 1 mm at the seed) a slab of the scan is cut out, 48
   voxels to either side. That is about six sheets, lying nearly flat above each other. In every column the surface prediction gives the
   places where a papyrus face may be: with holes, false ones, and faces grown together.
2. **Collect rules.** Walking along the layering from one column to the next, and back again, says "these two faces are the *same sheet*". Two faces
   that follow each other down a column say "*one sheet further*". There are hundreds of thousands of such rules in a slab, and some of them
   are wrong.
3. **Number all faces at once** so that the least possible weight of rules is broken. A wrong rule contradicts all the good ones around it and
   loses. This is the phase unwrapping problem; it is solved with a spanning tree, reweighted least squares, and graph cuts to whole numbers.
4. **Take out the clicked sheet**, carry it across small gaps along the layering seen in the CT, and lay it flat with as little stretching as
   possible.
5. **Look 2 mm further and start again** with the better surface. Every pass numbers everything afresh, so a mistake near the rim doesn't stick.

With six sheets in view at once, a false bridge between two of them stands out.

The surface prediction is the organisers' published one (`surface-m7`): for every voxel of the scan, whether a neural network takes it for the face of
a sheet. layercount has no network of its own.

## From Python

```python
from layercount.volumes import axis_at, default_cache, open_volume, scroll_axis, scroll_sources
from layercount.grow import unroll

ct_url, faces_url, um = scroll_sources("0139")
ct, faces = (open_volume(u, default_cache()) for u in (ct_url, faces_url))
z, y, x = 5373, 4509, 3436
centre = axis_at(
    scroll_axis("0139", default_cache()), z
)  # scroll_axis gives None where no axis is published: then y, x of the scroll's middle
r = unroll(ct, faces, (z, y, x), um, centre=centre)  # without a centre, front and back and all signs may be swapped
r.mesh  # (3, H, W): z, y, x of the flat sheet, NaN = nothing
r.neighbour(1)  # the next sheet, further into the papyrus
```

The numbered slab comes with it: `r.slab`, `r.numbers` (the sheet of every face, 0 is the one of the seed) and `r.broken` (the share of rules broken there).

## The scans it reads

`--scroll` always takes the same scan of a scroll, one that the organisers' surface prediction was made on. **Take the seed from that scan and no other.** Its name is in the first line of the log and in `meta.json`:

| Scroll | Scan | Scroll | Scan | Scroll | Scan |
|---|---|---|---|---|---|
| 0009B | `20260319104112` | 0343P | `20260304131111` | 0846A | `20250728152254` |
| 0125 | `20250821151825` | 0358 | `20250821151737` | 0846B | `20250804142305` |
| 0139 | `20250728140407` | 0483A | `20250521140913` | 1203 | `20250820131727` |
| 0175A | `20250521115057` | 0483B | `20251124083638` | 1218 | `20250521120456` |
| 0175B | `20250521125822` | 0490A | `20250521151210` | 1299 | `20260309130042` |
| 0191 | `20250821151635` | 0490B | `20250521151215` | 1447 | `20250521151220` |
| 0211 | `20250821151803` | 0500P2 | `20250820143440` | 1451 | `20260319101107` |
| 0257 | `20250821151750` | 0800 | `20250521135224` | 1545 | `20250821151648` |
| 0268 | `20251110183117` | 0813 | `20250821151723` | MAN5 | `20260311104824` |
| 0306B | `20250521133212` | 0814 | `20250804134230` | MANB | `20260323091048` |
| 0332 | `20251211183505` | 0826 | `20250821151701` | MANBp | `20251216152116` |
| 0343 | `20250521140437` | 0841 | `20250821151531` | Paris4 | `20260411134726` |

On 23 December 2026 ten of these scrolls (0125, 0191, 0211, 0257, 0268, 0358, 0813, 1203, 1218 and 1447) got a second, rebuilt scan, whose name begins with `20261223`. It is about 0.3 % longer. By
[villa issue 3139](https://github.com/ScrollPrize/villa/issues/3139), which also has the transforms, a point has nearly the same x and y in both, but its z differs by some tens of voxels. Where a sheet leans, that can be enough to land on the
next one.

## Front or back

Which side of the sheet is the front, and which way the layers count, follows from the scroll's axis. layercount knows the published ones of twelve scrolls (0125, 0139, 0211, 0332, 0358, 0800,
0813, 0826, 1203, 1451, MANB and Paris4). For the others give `--centre X Y`, the scroll's middle at the height of the seed, or `--umbilicus FILE`, an `umbilicus.json` like the organisers'.

**Without either, the middle of the scan stands in for the axis**, and above or below the ends of an axis its nearer end does. If the real one lies on the other side of the sheet, `flat.png` shows
the back, with the writing mirrored, and every layer number has the wrong sign. So the log warns, no `windings.json` is written, and `layercount-windings` doesn't start. There is no `windings.json`
either where the sheet stands nearly on edge as seen from the axis.

In the [test](../bench/README.md) the page showed the back at 5 of the 18 places in the two scrolls without a published axis, and at none of the other 32. Run again with `--centre` at the real
middle, all five showed the front, and got about as much of the right sheet as before. At the three in PHerc. 1447, where published windings allow a check, 451 of 456 pairs had the right sign (of points
within 14 voxels of a published winding). Only the sign: many sheets touch there, and more often than not the number of sheets between two points was wrong, mostly one too few
([more](../bench/README.md#a-crumpled-scroll-pherc-1447)).

The file for `--umbilicus` has to be drawn in the scan that is read; where it names another one, layercount stops. For the nine fine scans it also has to say how large its voxels are. The one in the
organisers' [spiral dataset of PHercParis4](https://dl.ash2txt.org/datasets/spiral_datasets/PHercParis4/) doesn't: it needs `"voxelsize_um": 9.6` in its `metadata`.

## Your own volumes

```sh
layercount --ct my_scan.zarr --faces my_prediction.zarr --voxel-um 9.4 --seed X Y Z          # OME-Zarr or Zarr, from a folder or the web
layercount --ct my_scan.zarr/2 --faces my_prediction.zarr --voxel-um 9.6 --level 2 --seed X Y Z   # a scan finer than 5 um, read two levels up
```

The two volumes must have the same shape and voxels of about 9 um; the prediction is 0 between the sheets and high (255) on their faces. With `--level 2` everything that you type and
everything that comes out is in voxels of the full-size scan, four to one of those that are read. The nine public scans finer than 5 um work like that by themselves.

The addresses of the open data work here as well, so also the second scan that five scrolls have with a prediction. The rebuilt scans of 23 December open too, but
there is no surface prediction for them yet.

**Without PyMaxflow** (the extra `fast`; it is GPL, and there is no ready-made package of it for Python 3.14 and later yet) scipy makes
the cuts. The README's example comes out the same to a twentieth of a voxel, but takes three times as long: 10 minutes instead of 3 on 4 cores.

**In a spiral fit** the nine fine scans are used at a quarter of the size. For files in full-size voxels the fit's README names `--scale-factor 4`; we have tried its import tool only with
files of the other scans, with the factor 1.

Beside the files that the README names, a run writes `layers.npz`, every numbered face with its doubts, and `report.json`, the size and the doubts of every pass.

## What it builds on

- The CT scans, the surface prediction, the published segments, VC3D and GrowPatch: the [Vesuvius Challenge](https://scrollprize.org), EduceLab and
  everyone behind the open data. The scans are under their own licence (CC BY-NC 4.0); this repository contains only small pictures of them.
- Numbering by graph cuts: J. Bioucas-Dias and G. Valadão, *Phase unwrapping via graph cuts*, IEEE Transactions on Image Processing, 2007.
  Others have numbered papyrus sheets like that before: [lattice-unroll](https://github.com/mrwatts88/lattice-unroll) (November 2026) on the ready-made spiral
  tracks of a whole scroll, [HerculeX](https://github.com/adambetka2/HerculeX) (November 2026) on the same surface prediction for whole slabs of a scroll,
  [HoloLock](https://github.com/HassamGani/hololock) (December 2026) on it in a box. layercount does it around one point. It needs no tracks, and the
  scroll's axis only to say which way is outwards.
- Following a face through a straightened slab goes back to the "pile" follower of the PHerc. 0358 First Letters entry by The Greek Library Team
  ([l-pommeret/PHerc0358-first-letters](https://github.com/l-pommeret/PHerc0358-first-letters), MIT licence), written anew here;
  [details](../THIRD_PARTY.md).
- Flattening: as-rigid-as-possible maps, O. Sorkine and M. Alexa 2007; L. Liu and others 2008.
- The surfaces it was tested against: PHerc. 0139, 0211, 0306B and 1447 from the open data, 0358 from The Greek Library Team's First Letters entry; and
  for comparison the whole-scroll sheets of [HerculeX](https://huggingface.co/datasets/broekzak/herculex_sheets).
- [wsm-v3-bridge](https://github.com/ToukoUrsin/wsm-v3-bridge), whose way of scoring winding numbers the counting test follows.
- Relative windings without a person, by others: [windcon](https://github.com/praysimanjuntak/windcon) between paths that it traces in the slices of the scan,
  [autowind](https://github.com/CanadaApollo6/vesuvius-spiral-chains) and [cohomowind](https://github.com/ybkim95/cohomowind) from a surface prediction,
  [windcert](https://github.com/Raj037/windcert) and [vesuvius-scrolling](https://github.com/Jashann/vesuvius-scrolling) from the organisers' Lasagna model. windcon, autowind and
  vesuvius-scrolling have tried theirs in spiral fits, with gains in some scrolls and losses in others.
- The two GrowPatch settings of the test: `seed_anchor_xyz` by Chase Hendrick ([villa #2063](https://github.com/ScrollPrize/villa/pull/2063)) and the merger lock by Po-Han Shih
  ([villa #2900](https://github.com/ScrollPrize/villa/pull/2900)).
