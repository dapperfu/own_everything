// Local speech recognition for one short interval of an uploaded movie (macOS 26+).
import Foundation
import AVFoundation
import Speech

struct Segment: Codable {
    let start: Double
    let end: Double
    let text: String
}
struct Narration: Codable {
    var status: String
    var duration: Double
    var start: Double
    var end: Double
    var language: String?
    var languageSource: String?
    var segments: [Segment] = []
    var detail: String?
}

func validLanguage(_ tag: String?) -> Bool {
    guard let tag else { return false }
    return !tag.isEmpty && tag != "und" && tag != "undetermined"
}

@available(macOS 26.0, *)
func listen() async throws -> Narration {
    let args = CommandLine.arguments
    let movie = AVURLAsset(url: URL(fileURLWithPath: args[1]))
    let duration = try await movie.load(.duration).seconds
    let requested = Double(args[3])!
    guard duration.isFinite, duration > 0, requested < duration else { throw CocoaError(.fileReadCorruptFile) }
    let from = max(0,requested-2), to = min(duration,requested+47)
    var output = Narration(status: "no-audio", duration: duration, start: from, end: to)
    guard let track = try await movie.loadTracks(withMediaType: .audio).first else { return output }

    let trackLanguage = try? await track.load(.extendedLanguageTag)
    let shortLanguage = try? await track.load(.languageCode)
    let code: String
    if !args[4].isEmpty {
        code=args[4]; output.languageSource="requested"
    } else if validLanguage(trackLanguage) {
        code=trackLanguage!; output.languageSource="audio track"
    } else if validLanguage(shortLanguage) {
        code=shortLanguage!; output.languageSource="audio track"
    } else {
        code=Locale.current.identifier; output.languageSource="dashboard host locale"
    }
    output.language = code
    guard let locale = await SpeechTranscriber.supportedLocale(equivalentTo: Locale(identifier:code)) else {
        output.status="unavailable"; output.detail="No local transcriber supports the requested language."; return output
    }
    output.language = locale.identifier
    let recognizer = SpeechTranscriber(locale: locale, preset: .transcription)
    if await AssetInventory.status(forModules:[recognizer]) != .installed {
        // This downloads a public language model. The recording stays on the host.
        guard ProcessInfo.processInfo.environment["CAD_SPEECH_OFFLINE_ONLY"] != "1" else {
            output.status="unavailable"; output.detail="The local speech model for this language is not installed."; return output
        }
        do {
            if let assets = try await AssetInventory.assetInstallationRequest(supporting:[recognizer]) {
                try await assets.downloadAndInstall()
            }
        } catch {
            output.status="unavailable"; output.detail="The local speech model could not be activated."; return output
        }
    }

    // Export only this track and interval. Independent clips keep memory bounded.
    let composition = AVMutableComposition()
    guard let audio = composition.addMutableTrack(withMediaType:.audio,preferredTrackID:kCMPersistentTrackID_Invalid)
    else { throw CocoaError(.fileReadCorruptFile) }
    let interval = CMTimeRange(start:CMTime(seconds:from,preferredTimescale:60000),
                               end:CMTime(seconds:to,preferredTimescale:60000))
    let trackTime = try await track.load(.timeRange)
    let available = CMTimeRangeGetIntersection(interval, otherRange:trackTime)
    guard available.duration.seconds > 0 else { output.status="no-speech";return output }
    try audio.insertTimeRange(available, of:track, at:.zero)
    let clip = URL(fileURLWithPath:args[2])
    guard let export = AVAssetExportSession(asset:composition,presetName:AVAssetExportPresetAppleM4A)
    else { throw CocoaError(.fileReadCorruptFile) }
    try await export.export(to:clip,as:.m4a)
    let file = try AVAudioFile(forReading:clip)
    let analyzer = SpeechAnalyzer(modules:[recognizer])
    let collector = Task {
        var segments: [Segment] = []
        for try await result in recognizer.results {
            let text = String(result.text.characters).trimmingCharacters(in:.whitespacesAndNewlines)
            guard !text.isEmpty else { continue }
            let start = min(to,max(from,available.start.seconds+result.range.start.seconds))
            let end = min(to,max(start,available.start.seconds+result.range.end.seconds))
            segments.append(Segment(start:start,end:end,text:text))
        }
        return segments
    }
    do {
        if let end = try await analyzer.analyzeSequence(from:file) {
            try await analyzer.finalizeAndFinish(through:end)
        } else {
            await analyzer.cancelAndFinishNow()
        }
        output.segments = try await collector.value
    } catch { collector.cancel(); throw error }
    output.status = output.segments.isEmpty ? "no-speech" : "transcribed"
    return output
}

if #available(macOS 26.0, *), CommandLine.arguments.count == 5 {
    do {
        let reply = try await listen()
        FileHandle.standardOutput.write(try JSONEncoder().encode(reply))
    } catch {
        FileHandle.standardError.write(Data(error.localizedDescription.utf8))
        exit(1)
    }
} else { exit(2) }
