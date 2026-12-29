# The INKWELL gallery

The same [index.html](../index.html) opens locally and on GitHub Pages. It includes a collection browser and four studies made from saved impressions. No framework, external service, install or server-side rendering is involved.

## Preview

Extract the archive. Open `index.html` from the INKWELL directory. For a test with a project path, go to the directory containing INKWELL and run

```sh
python3 -m http.server 8000 --bind 127.0.0.1
```

Visit <http://127.0.0.1:8000/INKWELL/>. Check `#begets` and `#catchlight` in the address bar. Select a work to inspect its original pixels. The left and right arrow keys change prints in the fitted view. Escape closes it. Open **How it works** to compare pressure, wash timing, simulated providence and strip coverage. Each study has its own score download.

Open [Four by Four](../index.html#four-by-four) to group the 16 Begets remixes by proposition or by original. Move the slider below a fitted print to reveal its source. Use **Actual pixels** to inspect the remix. The viewer reads [plate data](../examples/four-by-four/plates.js) and scans locally. Only the studio ZIP and wall PDF require GitHub release downloads. The original preview generator leaves this collection untouched.

## Publish from a branch

1. Put the **contents** of the extracted INKWELL folder at the repository root, including the empty `.nojekyll` file. The top level should contain `index.html`, `README.md`, `examples/` and `site/`. Use Git to transfer the complete tree. The original scores and scans are ordinary files.
2. After pushing the branch, open **Settings → Pages** in the repository. Under **Build and deployment**, choose **Deploy from a branch**. Select the branch holding these files and **/(root)**, then save.
3. Open the published site from Pages settings. On a standard GitHub project address the **Get started** section links back to the repository. For a custom domain, set the link on `#repo` in `index.html` and remove its `hidden` attribute if desired.

Publishing from the root makes the repository’s examples, scans and source files available from the site. The MIT grant covers the instrument. The creative works remain reserved under [ARTWORK.md](../ARTWORK.md). The gallery loads local WebP previews first. Full PNGs are requested on demand. The site includes no analytics or third-party requests.

GitHub documents [the branch and publishing folder settings](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site), [static sites and .nojekyll](https://docs.github.com/en/pages/getting-started-with-github-pages/creating-a-github-pages-site) and [Pages limits](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits).

## Maintain the site

The stylesheet and three scripts in the root HTML use the first 12 hexadecimal digits of each file’s SHA-256 digest as a URL version. After editing a file, update its `?v=` value in `index.html`. The gallery check reports the expected value. This keeps returning visitors from loading a previous collection browser with new markup.

The original editions live in [examples/begets](../examples/begets/) and [examples/catchlight](../examples/catchlight/). Each has a separate catalogue and print instructions. [site/data.js](../site/data.js) is a static copy of the metadata needed by the viewer, so that a local browser can read it without fetching JSON. It also stores six measurements of the same cold-press sheet. The original PNGs, tables, scores and PDFs remain in their edition directories.

For a new preview export, build the shared library, install the Python requirements and provide ImageMagick 7 with WebP support. From the repository root run

```sh
make
python3 tools/gallery_data.py
python3 tools/check_gallery.py
```

Rebuilding creates derivatives in `site/` only. Encoded preview bytes can differ across ImageMagick versions. Keep the two edition manifests in their original order, or update the descriptions and featured plate keys in the generator and viewer together. Update the release checksums after intentional changes.

## Archive verification

The root checksum list covers all distributed files except itself. Run `sha256sum -c SHA256SUMS.txt` on a fresh checkout. For an additional audit of the Begets scores, run `(cd examples/begets && python3 audit.py)`. The static check below verifies local references, preview sizes, score links, rights files and the saved stroke counts without compiling INKWELL.

```sh
python3 tools/check_gallery.py
```
