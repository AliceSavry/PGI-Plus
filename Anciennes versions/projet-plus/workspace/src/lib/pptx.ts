/* ============================================================
   Export a Projet Plus deck as a real .pptx presentation
   (Office Open XML, 16:9, one text slide per slide).
   Written in the browser: no library, no download of code.
   ============================================================ */

import {
  deckTheme,
  htmlToLines,
  slideTitleText,
  stripHtml,
  type Deck,
  type DeckTheme,
  type Slide,
} from "./presentation-data";

/* ------------------------------------------------------------
   ZIP writer (stored entries — valid for OOXML packages)
   ------------------------------------------------------------ */

const CRC_TABLE = (() => {
  const table = new Uint32Array(256);
  for (let index = 0; index < 256; index += 1) {
    let value = index;
    for (let bit = 0; bit < 8; bit += 1) {
      value = value & 1 ? 0xedb88320 ^ (value >>> 1) : value >>> 1;
    }
    table[index] = value >>> 0;
  }
  return table;
})();

function crc32(bytes: Uint8Array): number {
  let crc = 0xffffffff;
  for (const byte of bytes) {
    crc = CRC_TABLE[(crc ^ byte) & 0xff] ^ (crc >>> 8);
  }
  return (crc ^ 0xffffffff) >>> 0;
}

interface ZipInput {
  name: string;
  data: Uint8Array;
}

function zipStore(files: ZipInput[]): Blob {
  const encoder = new TextEncoder();
  const now = new Date();
  const time =
    ((now.getHours() & 0x1f) << 11) |
    ((now.getMinutes() & 0x3f) << 5) |
    (Math.floor(now.getSeconds() / 2) & 0x1f);
  const date =
    (((now.getFullYear() - 1980) & 0x7f) << 9) |
    (((now.getMonth() + 1) & 0x0f) << 5) |
    (now.getDate() & 0x1f);

  const parts: BlobPart[] = [];
  const central: Uint8Array[] = [];
  let offset = 0;

  for (const file of files) {
    const nameBytes = encoder.encode(file.name);
    const crc = crc32(file.data);
    const local = new Uint8Array(30 + nameBytes.length);
    const view = new DataView(local.buffer);
    view.setUint32(0, 0x04034b50, true);
    view.setUint16(4, 20, true);
    view.setUint16(6, 0x0800, true);
    view.setUint16(8, 0, true);
    view.setUint16(10, time, true);
    view.setUint16(12, date, true);
    view.setUint32(14, crc, true);
    view.setUint32(18, file.data.length, true);
    view.setUint32(22, file.data.length, true);
    view.setUint16(26, nameBytes.length, true);
    view.setUint16(28, 0, true);
    local.set(nameBytes, 30);

    const centralHeader = new Uint8Array(46 + nameBytes.length);
    const centralView = new DataView(centralHeader.buffer);
    centralView.setUint32(0, 0x02014b50, true);
    centralView.setUint16(4, 20, true);
    centralView.setUint16(6, 20, true);
    centralView.setUint16(8, 0x0800, true);
    centralView.setUint16(10, 0, true);
    centralView.setUint16(12, time, true);
    centralView.setUint16(14, date, true);
    centralView.setUint32(16, crc, true);
    centralView.setUint32(20, file.data.length, true);
    centralView.setUint32(24, file.data.length, true);
    centralView.setUint16(28, nameBytes.length, true);
    centralView.setUint16(30, 0, true);
    centralView.setUint16(32, 0, true);
    centralView.setUint16(34, 0, true);
    centralView.setUint16(36, 0, true);
    centralView.setUint32(38, 0, true);
    centralView.setUint32(42, offset, true);
    centralHeader.set(nameBytes, 46);

    parts.push(local as unknown as BlobPart, file.data as unknown as BlobPart);
    central.push(centralHeader);
    offset += local.length + file.data.length;
  }

  const centralSize = central.reduce((total, header) => total + header.length, 0);
  const end = new Uint8Array(22);
  const endView = new DataView(end.buffer);
  endView.setUint32(0, 0x06054b50, true);
  endView.setUint16(8, files.length, true);
  endView.setUint16(10, files.length, true);
  endView.setUint32(12, centralSize, true);
  endView.setUint32(16, offset, true);

  return new Blob(
    [
      ...parts,
      ...central.map((header) => header as unknown as BlobPart),
      end as unknown as BlobPart,
    ],
    {
      type: "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    },
  );
}

/* ------------------------------------------------------------
   XML helpers
   ------------------------------------------------------------ */

function xml(value: string): string {
  return value
    .replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/g, "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&apos;");
}

function color(value: string, fallback = "1D2B3A"): string {
  const hex = value.replace("#", "").trim();
  return /^[0-9a-fA-F]{6}$/.test(hex) ? hex.toUpperCase() : fallback;
}

function emu(inches: number): number {
  return Math.round(inches * 914400);
}

interface TextShapeOptions {
  id: number;
  name: string;
  paragraphs: string[];
  x: number;
  y: number;
  width: number;
  height: number;
  size: number;
  bold?: boolean;
  italic?: boolean;
  fill: string;
  align?: "l" | "ctr" | "r";
  anchor?: "t" | "ctr" | "b";
  bullets?: boolean;
}

function textShape(options: TextShapeOptions): string {
  const {
    id,
    name,
    paragraphs,
    x,
    y,
    width,
    height,
    size,
    bold = false,
    italic = false,
    fill,
    align = "l",
    anchor = "t",
    bullets = false,
  } = options;
  const paragraphsXml = paragraphs
    .map((line) => {
      const properties = bullets
        ? `<a:pPr marL="285750" indent="-285750" algn="${align}"><a:spcAft><a:spcPts val="800"/></a:spcAft><a:buFont typeface="Arial"/><a:buChar char="•"/></a:pPr>`
        : `<a:pPr algn="${align}"><a:spcAft><a:spcPts val="${bullets ? 800 : 1200}"/></a:spcAft></a:pPr>`;
      return `<a:p>${properties}<a:r><a:rPr lang="fr-FR" sz="${Math.round(
        size * 100,
      )}"${bold ? ' b="1"' : ""}${italic ? ' i="1"' : ""} dirty="0"><a:solidFill><a:srgbClr val="${color(
        fill,
      )}"/></a:solidFill><a:latin typeface="+mn-lt"/></a:rPr><a:t>${xml(line)}</a:t></a:r></a:p>`;
    })
    .join("");
  return `<p:sp><p:nvSpPr><p:cNvPr id="${id}" name="${xml(name)}"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr><p:spPr><a:xfrm><a:off x="${emu(
    x,
  )}" y="${emu(y)}"/><a:ext cx="${emu(width)}" cy="${emu(height)}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:noFill/></p:spPr><p:txBody><a:bodyPr wrap="square" lIns="0" tIns="0" rIns="0" bIns="0" anchor="${anchor}"><a:normAutofit/></a:bodyPr><a:lstStyle/>${paragraphsXml}</p:txBody></p:sp>`;
}

function emptyGroup(): string {
  return `<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>`;
}

/* ------------------------------------------------------------
   Theme, master, layout (the minimum PowerPoint accepts)
   ------------------------------------------------------------ */

function themeXml(theme: DeckTheme): string {
  const ink = color(theme.ink);
  const muted = color(theme.muted);
  const bg = color(theme.bg);
  const surface = color(theme.surface);
  const accent = color(theme.accent);
  const accentSoft = color(theme.accentSoft);
  const font = theme.body.replace(/"/g, "").split(",")[0].trim() || "Calibri";
  return `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="Projet Plus">
<a:themeElements>
<a:clrScheme name="Projet Plus"><a:dk1><a:srgbClr val="${ink}"/></a:dk1><a:lt1><a:srgbClr val="FFFFFF"/></a:lt1><a:dk2><a:srgbClr val="${surface}"/></a:dk2><a:lt2><a:srgbClr val="${bg}"/></a:lt2><a:accent1><a:srgbClr val="${accent}"/></a:accent1><a:accent2><a:srgbClr val="${accentSoft}"/></a:accent2><a:accent3><a:srgbClr val="${muted}"/></a:accent3><a:accent4><a:srgbClr val="${ink}"/></a:accent4><a:accent5><a:srgbClr val="${accent}"/></a:accent5><a:accent6><a:srgbClr val="${muted}"/></a:accent6><a:hlink><a:srgbClr val="${accent}"/></a:hlink><a:folHlink><a:srgbClr val="${muted}"/></a:folHlink></a:clrScheme>
<a:fontScheme name="Projet Plus"><a:majorFont><a:latin typeface="${xml(font)}"/><a:ea typeface=""/><a:cs typeface=""/></a:majorFont><a:minorFont><a:latin typeface="${xml(font)}"/><a:ea typeface=""/><a:cs typeface=""/></a:minorFont></a:fontScheme>
<a:fmtScheme name="Projet Plus"><a:fillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:fillStyleLst><a:lnStyleLst><a:ln w="6350" cap="flat" cmpd="sng" algn="ctr"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:prstDash val="solid"/></a:ln><a:ln w="12700" cap="flat" cmpd="sng" algn="ctr"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:prstDash val="solid"/></a:ln><a:ln w="19050" cap="flat" cmpd="sng" algn="ctr"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:prstDash val="solid"/></a:ln></a:lnStyleLst><a:effectStyleLst><a:effectStyle><a:effectLst/></a:effectStyle><a:effectStyle><a:effectLst/></a:effectStyle><a:effectStyle><a:effectLst/></a:effectStyle></a:effectStyleLst><a:bgFillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:bgFillStyleLst></a:fmtScheme>
</a:themeElements>
</a:theme>`;
}

function slideMasterXml(theme: DeckTheme): string {
  return `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sldMaster xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"><p:cSld><p:bg><p:bgPr><a:solidFill><a:srgbClr val="${color(
    theme.bg,
  )}"/></a:solidFill><a:effectLst/></p:bgPr></p:bg><p:spTree>${emptyGroup()}</p:spTree></p:cSld><p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/><p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst></p:sldMaster>`;
}

function slideLayoutXml(): string {
  return `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sldLayout xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" type="blank" preserve="1"><p:cSld name="Vide"><p:spTree>${emptyGroup()}</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>`;
}

const REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships";
const OFFICE_REL =
  "http://schemas.openxmlformats.org/officeDocument/2006/relationships";

function relationships(
  entries: { id: string; type: string; target: string }[],
): string {
  return `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="${REL_NS}">${entries
    .map(
      (entry) =>
        `<Relationship Id="${entry.id}" Type="${entry.type}" Target="${xml(entry.target)}"/>`,
    )
    .join("")}</Relationships>`;
}

/* ------------------------------------------------------------
   One slide
   ------------------------------------------------------------ */

interface SlideContent {
  title: string;
  lines: string[];
  notes: string;
  alt: string;
}

function slideContent(slide: Slide): SlideContent {
  const title = slideTitleText(slide) || "Sans titre";
  const body = htmlToLines(slide.body);
  const altLines = slide.alt
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);
  return {
    title,
    lines:
      slide.layout === "diagram"
        ? (slide.diagram?.labels ?? []).filter(Boolean)
        : slide.layout === "twoCols"
          ? [...body, ...altLines]
          : body.length
            ? body
            : altLines,
    alt: altLines.join(" "),
    notes: slide.notes.trim(),
  };
}

function backgroundXml(theme: DeckTheme): string {
  return `<p:bg><p:bgPr><a:solidFill><a:srgbClr val="${color(
    theme.bg,
  )}"/></a:solidFill><a:effectLst/></p:bgPr></p:bg>`;
}

function slideXml(
  slide: Slide,
  theme: DeckTheme,
  index: number,
  imageRel: string | null,
): string {
  const content = slideContent(slide);
  const ink = color(theme.ink);
  const muted = color(theme.muted);
  const accent = color(theme.accent);
  const shapes: string[] = [];
  let shapeId = 2;

  const addText = (options: Omit<TextShapeOptions, "id" | "name"> & { name?: string }) => {
    shapes.push(
      textShape({
        ...options,
        id: shapeId,
        name: options.name ?? `Texte ${shapeId - 1}`,
      }),
    );
    shapeId += 1;
  };

  switch (slide.layout) {
    case "cover":
      addText({
        paragraphs: [content.title],
        x: 0.9,
        y: 2.1,
        width: 11.5,
        height: 1.9,
        size: 52,
        bold: true,
        fill: ink,
        align: "l",
        anchor: "b",
      });
      if (content.alt || content.lines.length) {
        addText({
          paragraphs: content.alt ? [content.alt] : content.lines.slice(0, 3),
          x: 0.9,
          y: 4.15,
          width: 8.6,
          height: 1.4,
          size: 20,
          fill: muted,
        });
      }
      shapes.push(
        `<p:sp><p:nvSpPr><p:cNvPr id="${shapeId}" name="Trait"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr><p:spPr><a:xfrm><a:off x="${emu(
          0.92,
        )}" y="${emu(3.95)}"/><a:ext cx="${emu(1.1)}" cy="${emu(0.06)}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:solidFill><a:srgbClr val="${accent}"/></a:solidFill><a:ln><a:noFill/></a:ln></p:spPr></p:sp>`,
      );
      shapeId += 1;
      break;
    case "section":
      addText({
        paragraphs: [content.title],
        x: 0.9,
        y: 2.5,
        width: 11.5,
        height: 1.6,
        size: 46,
        bold: true,
        fill: accent,
        align: "ctr",
        anchor: "ctr",
      });
      if (content.alt) {
        addText({
          paragraphs: [content.alt],
          x: 1.6,
          y: 4.15,
          width: 10,
          height: 1,
          size: 18,
          fill: muted,
          align: "ctr",
        });
      }
      break;
    case "quote":
      addText({
        paragraphs: content.lines.length ? content.lines : [content.title],
        x: 1.2,
        y: 1.8,
        width: 10.8,
        height: 3.1,
        size: 34,
        italic: true,
        fill: ink,
        align: "ctr",
        anchor: "ctr",
      });
      if (content.alt) {
        addText({
          paragraphs: [content.alt],
          x: 1.6,
          y: 5.1,
          width: 10,
          height: 0.8,
          size: 16,
          fill: muted,
          align: "ctr",
        });
      }
      break;
    case "metric":
      addText({
        paragraphs: [content.title],
        x: 0.9,
        y: 2.2,
        width: 11.5,
        height: 2.1,
        size: 88,
        bold: true,
        fill: accent,
        align: "ctr",
        anchor: "b",
      });
      if (content.lines.length) {
        addText({
          paragraphs: content.lines.slice(0, 3),
          x: 1.6,
          y: 4.5,
          width: 10,
          height: 1.5,
          size: 22,
          fill: muted,
          align: "ctr",
        });
      }
      break;
    case "image":
      addText({
        paragraphs: [content.title],
        x: 0.9,
        y: 0.55,
        width: 11.5,
        height: 1,
        size: 32,
        bold: true,
        fill: ink,
      });
      if (imageRel) {
        shapes.push(
          `<p:pic><p:nvPicPr><p:cNvPr id="${shapeId}" name="Image ${index + 1}"/><p:cNvPicPr><a:picLocks noChangeAspect="1"/></p:cNvPicPr><p:nvPr/></p:nvPicPr><p:blipFill><a:blip r:embed="${imageRel}"/><a:stretch><a:fillRect/></a:stretch></p:blipFill><p:spPr><a:xfrm><a:off x="${emu(
            0.9,
          )}" y="${emu(1.75)}"/><a:ext cx="${emu(11.5)}" cy="${emu(
            4.2,
          )}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr></p:pic>`,
        );
        shapeId += 1;
      } else if (content.alt) {
        addText({
          paragraphs: [content.alt],
          x: 0.9,
          y: 2.6,
          width: 11.5,
          height: 2,
          size: 22,
          fill: muted,
          align: "ctr",
          anchor: "ctr",
        });
      }
      break;
    case "diagram":
      addText({
        paragraphs: [content.title],
        x: 0.9,
        y: 0.55,
        width: 11.5,
        height: 1.1,
        size: 32,
        bold: true,
        fill: ink,
      });
      addText({
        paragraphs: content.lines.length ? content.lines : ["Diagramme"],
        x: 0.9,
        y: 1.95,
        width: 11.5,
        height: 3.9,
        size: 20,
        fill: ink,
        bullets: true,
      });
      if (content.alt) {
        addText({
          paragraphs: [content.alt],
          x: 0.9,
          y: 6.15,
          width: 11.5,
          height: 0.6,
          size: 13,
          fill: muted,
        });
      }
      break;
    case "twoCols": {
      addText({
        paragraphs: [content.title],
        x: 0.9,
        y: 0.6,
        width: 11.5,
        height: 1.1,
        size: 34,
        bold: true,
        fill: ink,
      });
      const mid = Math.ceil(content.lines.length / 2);
      const left = content.lines.slice(0, mid);
      const right = content.lines.slice(mid);
      addText({
        paragraphs: left.length ? left : [" "],
        x: 0.9,
        y: 1.95,
        width: 5.3,
        height: 4.4,
        size: 18,
        fill: ink,
        bullets: true,
      });
      if (right.length) {
        addText({
          paragraphs: right,
          x: 6.9,
          y: 1.95,
          width: 5.3,
          height: 4.4,
          size: 18,
          fill: muted,
          bullets: true,
        });
      }
      break;
    }
    case "title":
      addText({
        paragraphs: [content.title],
        x: 0.9,
        y: 2.2,
        width: 11.5,
        height: 2.2,
        size: 46,
        bold: true,
        fill: ink,
        align: "ctr",
        anchor: "ctr",
      });
      if (content.alt) {
        addText({
          paragraphs: [content.alt],
          x: 1.6,
          y: 4.6,
          width: 10,
          height: 1,
          size: 20,
          fill: muted,
          align: "ctr",
        });
      }
      break;
    default:
      addText({
        paragraphs: [content.title],
        x: 0.9,
        y: 0.55,
        width: 11.5,
        height: 1.2,
        size: 34,
        bold: true,
        fill: ink,
      });
      addText({
        paragraphs: content.lines.length ? content.lines : [" "],
        x: 0.9,
        y: 2,
        width: 11.5,
        height: 4.4,
        size: 19,
        fill: ink,
        bullets: true,
      });
      break;
  }

  return `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"><p:cSld>${backgroundXml(
    theme,
  )}<p:spTree>${emptyGroup()}${shapes.join("")}</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>`;
}

/* ------------------------------------------------------------
   Package
   ------------------------------------------------------------ */

function parseDataImage(value: string): { bytes: Uint8Array; extension: string; mime: string } | null {
  const match = /^data:image\/(png|jpe?g);base64,([\s\S]+)$/i.exec(value);
  if (!match) return null;
  try {
    const binary = atob(match[2]);
    const bytes = new Uint8Array(binary.length);
    for (let index = 0; index < binary.length; index += 1) {
      bytes[index] = binary.charCodeAt(index);
    }
    const extension = match[1].toLowerCase() === "png" ? "png" : "jpeg";
    return { bytes, extension, mime: `image/${extension}` };
  } catch {
    return null;
  }
}

export function exportDeckToPptx(deck: Deck): Blob {
  const theme = deckTheme(deck.theme);
  const encoder = new TextEncoder();
  const encoderXml = (value: string) => encoder.encode(value);
  const files: ZipInput[] = [];
  const mediaFiles: { name: string; bytes: Uint8Array; extension: string }[] = [];

  files.push({
    name: "[Content_Types].xml",
    data: encoderXml(`<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Default Extension="png" ContentType="image/png"/><Default Extension="jpeg" ContentType="image/jpeg"/><Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/><Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"/><Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"/><Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>${deck.slides
    .map(
      (_, index) =>
        `<Override PartName="/ppt/slides/slide${index + 1}.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>`,
    )
    .join("")}<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/><Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/></Types>`),
  });

  files.push({
    name: "_rels/.rels",
    data: encoderXml(relationships([
      { id: "rId1", type: `${OFFICE_REL}/officeDocument`, target: "ppt/presentation.xml" },
      {
        id: "rId2",
        type: "http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties",
        target: "docProps/core.xml",
      },
      { id: "rId3", type: `${OFFICE_REL}/extended-properties`, target: "docProps/app.xml" },
    ])),
  });

  const now = new Date().toISOString();
  files.push({
    name: "docProps/core.xml",
    data: encoderXml(`<?xml version="1.0" encoding="UTF-8" standalone="yes"?><cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" xmlns:dcmitype="http://purl.org/dc/dcmitype/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"><dc:title>${xml(
      deck.title,
    )}</dc:title><dc:creator>Projet Plus</dc:creator><cp:lastModifiedBy>Projet Plus</cp:lastModifiedBy><dcterms:created xsi:type="dcterms:W3CDTF">${now}</dcterms:created><dcterms:modified xsi:type="dcterms:W3CDTF">${now}</dcterms:modified></cp:coreProperties>`),
  });

  files.push({
    name: "docProps/app.xml",
    data: encoderXml(`<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties" xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes"><Application>Projet Plus</Application><PresentationFormat>Écran 16:9</PresentationFormat><Slides>${deck.slides.length}</Slides><Notes>0</Notes><HiddenSlides>0</HiddenSlides><MMClips>0</MMClips><ScaleCrop>false</ScaleCrop></Properties>`),
  });

  files.push({ name: "ppt/theme/theme1.xml", data: encoderXml(themeXml(theme)) });
  files.push({
    name: "ppt/slideMasters/slideMaster1.xml",
    data: encoderXml(slideMasterXml(theme)),
  });
  files.push({
    name: "ppt/slideMasters/_rels/slideMaster1.xml.rels",
    data: encoderXml(relationships([
      { id: "rId1", type: `${OFFICE_REL}/slideLayout`, target: "../slideLayouts/slideLayout1.xml" },
      { id: "rId2", type: `${OFFICE_REL}/theme`, target: "../theme/theme1.xml" },
    ])),
  });
  files.push({
    name: "ppt/slideLayouts/slideLayout1.xml",
    data: encoderXml(slideLayoutXml()),
  });
  files.push({
    name: "ppt/slideLayouts/_rels/slideLayout1.xml.rels",
    data: encoderXml(relationships([
      { id: "rId1", type: `${OFFICE_REL}/slideMaster`, target: "../slideMasters/slideMaster1.xml" },
    ])),
  });

  const slideIds: { id: number; rel: string }[] = [];
  deck.slides.forEach((slide, index) => {
    let imageRel: string | null = null;
    if (slide.layout === "image" && slide.image) {
      const image = parseDataImage(slide.image);
      if (image) {
        const name = `ppt/media/image${mediaFiles.length + 1}.${image.extension}`;
        mediaFiles.push({ name, bytes: image.bytes, extension: image.extension });
        imageRel = "rId2";
      }
    }
    files.push({
      name: `ppt/slides/slide${index + 1}.xml`,
      data: encoderXml(slideXml(slide, theme, index, imageRel)),
    });
    const rels = [
      { id: "rId1", type: `${OFFICE_REL}/slideLayout`, target: "../slideLayouts/slideLayout1.xml" },
    ];
    if (imageRel) {
      rels.push({
        id: imageRel,
        type: `${OFFICE_REL}/image`,
        target: `../media/image${mediaFiles.length}.${mediaFiles[mediaFiles.length - 1].extension}`,
      });
    }
    files.push({
      name: `ppt/slides/_rels/slide${index + 1}.xml.rels`,
      data: encoderXml(relationships(rels)),
    });
    slideIds.push({ id: 256 + index, rel: `rId${index + 2}` });
  });

  mediaFiles.forEach((media) => files.push({ name: media.name, data: media.bytes }));

  files.push({
    name: "ppt/presentation.xml",
    data: encoderXml(`<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:presentation xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" saveSubsetFonts="1"><p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst><p:sldIdLst>${slideIds
      .map((entry) => `<p:sldId id="${entry.id}" r:id="${entry.rel}"/>`)
      .join("")}</p:sldIdLst><p:sldSz cx="12192000" cy="6858000"/><p:notesSz cx="6858000" cy="9144000"/></p:presentation>`),
  });

  const presentationRels = [
    { id: "rId1", type: `${OFFICE_REL}/slideMaster`, target: "slideMasters/slideMaster1.xml" },
    ...deck.slides.map((_, index) => ({
      id: `rId${index + 2}`,
      type: `${OFFICE_REL}/slide`,
      target: `slides/slide${index + 1}.xml`,
    })),
  ];
  files.push({
    name: "ppt/_rels/presentation.xml.rels",
    data: encoderXml(relationships(presentationRels)),
  });

  return zipStore(files);
}

export function downloadDeck(deck: Deck) {
  const blob = exportDeckToPptx(deck);
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  const slug =
    deck.title
      .toLowerCase()
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/(^-|-$)/g, "") || "presentation";
  anchor.href = url;
  anchor.download = `${slug}.pptx`;
  anchor.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 2000);
}
