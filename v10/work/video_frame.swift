import Foundation
import AVFoundation
import ImageIO

let args = CommandLine.arguments
guard args.count == 4 || args.count == 5, let seconds = Double(args[3]), seconds.isFinite, seconds >= 0 else { exit(2) }
// An optional fifth argument is the longest side in pixels; 0 keeps the recorded resolution.
let limit = args.count == 5 ? (Double(args[4]) ?? 960) : 960
let asset = AVURLAsset(url: URL(fileURLWithPath: args[1]))
let duration = try await asset.load(.duration).seconds
guard duration.isFinite, seconds < duration else { exit(2) }
let frames = AVAssetImageGenerator(asset: asset)
frames.appliesPreferredTrackTransform = true
if limit > 0 { frames.maximumSize = CGSize(width: limit, height: limit) }
let time = CMTime(seconds: seconds, preferredTimescale: 600)
frames.requestedTimeToleranceBefore = .zero
frames.requestedTimeToleranceAfter = .zero
let decoded: (image: CGImage, actualTime: CMTime)
do {
    decoded = try await frames.image(at: time)
} catch {
    // When this exact time has no decodable sample, use the closest adjacent frame.
    frames.requestedTimeToleranceBefore = CMTime(seconds: 0.5, preferredTimescale: 600)
    frames.requestedTimeToleranceAfter = frames.requestedTimeToleranceBefore
    decoded = try await frames.image(at: time)
}
let output = URL(fileURLWithPath: args[2]) as CFURL
guard let destination = CGImageDestinationCreateWithURL(output, "public.jpeg" as CFString, 1, nil) else { exit(3) }
CGImageDestinationAddImage(destination, decoded.image, [kCGImageDestinationLossyCompressionQuality: 0.78] as CFDictionary)
guard CGImageDestinationFinalize(destination) else { exit(3) }
print(decoded.actualTime.seconds)
