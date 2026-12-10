import Foundation
import AppKit
import PDFKit
import Vision
import ImageIO

enum OCRIssue: Error { case input, pages, image }
struct OCRResult: Encodable { let pages: [String]; let warnings: [String] }

func recognise(_ cg: CGImage) throws -> String {
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    let supported = try request.supportedRecognitionLanguages()
    let languages = ["fr-FR", "en-US"].filter { supported.contains($0) }
    if !languages.isEmpty { request.recognitionLanguages = languages }
    request.usesLanguageCorrection = true
    try VNImageRequestHandler(cgImage: cg, options: [:]).perform([request])
    return (request.results ?? []).prefix(1000)
        .compactMap { $0.topCandidates(1).first?.string }.joined(separator: "\n")
}

func run() throws -> OCRResult {
    guard CommandLine.arguments.count == 2 else { throw OCRIssue.input }
    let url = URL(fileURLWithPath: CommandLine.arguments[1])
    let resource = try url.resourceValues(forKeys: [.isRegularFileKey, .fileSizeKey])
    guard resource.isRegularFile == true, let size = resource.fileSize, size > 0, size <= 10_485_760 else { throw OCRIssue.input }
    let kind = url.pathExtension.lowercased()
    if kind == "pdf" {
        guard let pdf = PDFDocument(url: url), !pdf.isLocked, pdf.pageCount > 0 else { throw OCRIssue.input }
        let limit = min(pdf.pageCount, 6)
        var pages = [String](), warnings = [String]()
        if pdf.pageCount > limit { warnings.append("Seules les six premières pages ont été lues.") }
        for i in 0..<limit {
            guard let page = pdf.page(at:i) else { throw OCRIssue.pages }
            if let text = page.string, text.trimmingCharacters(in:.whitespacesAndNewlines).count >= 40 {
                pages.append(String(text.prefix(60_000)))
            } else {
                let b = page.bounds(for:.mediaBox)
                guard b.width > 0, b.height > 0, b.width.isFinite, b.height.isFinite else { throw OCRIssue.pages }
                let scale = min(2200 / max(b.width, b.height), 4.0)
                let ns = page.thumbnail(of:CGSize(width:b.width*scale,height:b.height*scale),for:.mediaBox)
                var rect = CGRect(origin:.zero,size:ns.size)
                guard let cg = ns.cgImage(forProposedRect:&rect,context:nil,hints:nil) else { throw OCRIssue.image }
                pages.append(try recognise(cg))
            }
        }
        return OCRResult(pages:pages,warnings:warnings)
    }
    guard ["png","jpg","jpeg","tif","tiff"].contains(kind),
          let source = CGImageSourceCreateWithURL(url as CFURL,[kCGImageSourceShouldCache:false] as CFDictionary),
          let cg = CGImageSourceCreateThumbnailAtIndex(source,0,
              [kCGImageSourceCreateThumbnailFromImageAlways:true,
               kCGImageSourceCreateThumbnailWithTransform:true,
               kCGImageSourceThumbnailMaxPixelSize:2200] as CFDictionary) else { throw OCRIssue.image }
    return OCRResult(pages:[try recognise(cg)],warnings:CGImageSourceGetCount(source)>1 ? ["Seule la première image a été lue."] : [])
}
do {
    let data = try JSONEncoder().encode(run())
    FileHandle.standardOutput.write(data)
} catch {
    FileHandle.standardError.write(Data("OCR local indisponible pour cette pièce.\n".utf8))
    exit(2)
}

