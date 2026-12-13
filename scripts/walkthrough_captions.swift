// Renders one caption bar PNG per line of a text file, for scripts/walkthrough.sh to overlay with
// ffmpeg. Homebrew's ffmpeg is built without drawtext, so captions are drawn here with AppKit.
//
// Usage: swift walkthrough_captions.swift <captions.txt> <out-dir> <width> <height>
// Line N of the text file becomes <out-dir>/caption-N.png (counting from 0).
import AppKit

let args = CommandLine.arguments
guard args.count == 5, let width = Int(args[3]), let height = Int(args[4]),
      let text = try? String(contentsOfFile: args[1], encoding: .utf8) else {
    FileHandle.standardError.write(Data("usage: walkthrough_captions.swift <captions.txt> <out-dir> <width> <height>\n".utf8))
    exit(2)
}

let outDir = args[2]
let lines = text.split(separator: "\n", omittingEmptySubsequences: true).map(String.init)
let paragraph = NSMutableParagraphStyle()
paragraph.alignment = .center
paragraph.lineBreakMode = .byWordWrapping
let attributes: [NSAttributedString.Key: Any] = [
    .font: NSFont.systemFont(ofSize: CGFloat(width) / 21, weight: .semibold),
    .foregroundColor: NSColor.white,
    .paragraphStyle: paragraph
]

for (index, line) in lines.enumerated() {
    guard let rep = NSBitmapImageRep(
        bitmapDataPlanes: nil, pixelsWide: width, pixelsHigh: height, bitsPerSample: 8,
        samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB,
        bytesPerRow: 0, bitsPerPixel: 0
    ), let context = NSGraphicsContext(bitmapImageRep: rep) else { exit(1) }
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = context
    NSColor(calibratedRed: 0.07, green: 0.12, blue: 0.2, alpha: 1).setFill()
    NSRect(x: 0, y: 0, width: width, height: height).fill()
    let inset: CGFloat = 24
    let box = NSRect(x: inset, y: 0, width: CGFloat(width) - inset * 2, height: CGFloat(height))
    let measured = (line as NSString).boundingRect(
        with: box.size, options: [.usesLineFragmentOrigin], attributes: attributes)
    let textRect = NSRect(x: box.minX, y: (box.height - measured.height) / 2, width: box.width, height: measured.height)
    (line as NSString).draw(with: textRect, options: [.usesLineFragmentOrigin], attributes: attributes)
    NSGraphicsContext.restoreGraphicsState()
    guard let png = rep.representation(using: .png, properties: [:]) else { exit(1) }
    try png.write(to: URL(fileURLWithPath: "\(outDir)/caption-\(index).png"))
}
