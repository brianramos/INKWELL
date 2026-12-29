# Begets · Four by Four

[Compare the prints](https://brianramos.github.io/INKWELL/#four-by-four) · [Contact sheet](Begets-16.png) · [Ledger](Ledger.csv) · [Studio ZIP and wall PDF](https://github.com/brianramos/INKWELL/releases/tag/begets-four-by-four)

Each interpreter took one proposition through the four Begets wall scores in the same order. Ivory’s *Sounding*, Flint’s *Where the Current Divides*, Onyx’s *Roost* and Opal’s *Each Hill Has Its Own Dawn* supply the original paths.

| Plates | Proposition | Series | Interpreter |
|---|---|---|---|
| 01–04 | Light begets Light | [Borrowed Suns](ll/artist.py) | Codex |
| 05–08 | Light begets Darkness | [Afterimage](ld/artist.py) | Agent I |
| 09–12 | Darkness begets Darkness | [The Transit](dd/artist.py) | Agent II |
| 13–16 | Darkness begets Light | [The Seam of Night](dl/artist.py) | Agent III |

Four AI interpreters from the same model family independently wrote the four programs and reviewed proofs. The remixes vary path selection, geometry, order, force, speed, instrument, ink load, paper and optical tints. The original commission’s stroke minimum applied only to the originals. See [artwork rights](../../ARTWORK.md).

## Replay a score

The studio ZIP includes a standalone gallery and an INKWELL 2.1.0 source subset. To use it, extract the ZIP and follow Edition/Notes.md. In a repository checkout the player uses the root engine and reads gzip-compressed scores directly. A local uncompressed .nib file takes precedence.

Work in a copy on Linux or WSL with the [build requirements](../../README.md). From the repository root, render the first plate with the following commands. Playback overwrites the corresponding PNG.

```sh
make -j4
cd examples/four-by-four
python3 studio.py play ll ivory
```

To change the performance, edit ll/artist.py using [the interface](API.txt). Run `python3 studio.py proof ll ivory` to compose a new score and proof, then repeat the play command for a final scan. This player extends the Begets sample runner for the linear timing format used here. The previews, ledger and plate records describe the published edition and stay fixed when you edit a score.

For wall prints, use actual size in the PDF. The score sheets are enlarged tenfold from 525 dpi to approximately 52.5 ppi. The PNGs retain the score resolution. Use the wall dimensions in the ledger if printing from a PNG.
