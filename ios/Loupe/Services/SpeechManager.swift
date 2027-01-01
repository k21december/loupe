import Foundation
import Speech
import AVFoundation

// MARK: - ElevenLabs Voice Directory

struct ElevenLabsVoice: Identifiable, Codable, Hashable {
    let id: String
    let name: String
    let description: String
    let gender: String

    var icon: String {
        gender == "female" ? "person.crop.circle.fill" : "person.crop.circle"
    }

    static let allVoices: [ElevenLabsVoice] = [
        ElevenLabsVoice(id: "21m00Tcm4TlvDq8ikWAM", name: "Rachel", description: "Calm & warm", gender: "female"),
        ElevenLabsVoice(id: "29vD33N1CtxCmqQRPOHJ", name: "Drew", description: "Well-rounded", gender: "male"),
        ElevenLabsVoice(id: "2EiwWnXFnvU5JabPnv8n", name: "Clyde", description: "Deep & strong", gender: "male"),
        ElevenLabsVoice(id: "5Q0t7uMcjvnagumLfvZi", name: "Paul", description: "Ground news", gender: "male"),
        ElevenLabsVoice(id: "AZnzlk1XvdvUeBnXmlld", name: "Domi", description: "Assertive", gender: "female"),
        ElevenLabsVoice(id: "CYw3kZ02Hs0563khs1Fj", name: "Dave", description: "British conversational", gender: "male"),
        ElevenLabsVoice(id: "D38z5RcWu1voky8WS1ja", name: "Fin", description: "Irish", gender: "male"),
        ElevenLabsVoice(id: "EXAVITQu4vr4xnSDxMaL", name: "Sarah", description: "Soft & young", gender: "female"),
        ElevenLabsVoice(id: "ErXwobaYiN019PkySvjV", name: "Antoni", description: "Well-rounded", gender: "male"),
        ElevenLabsVoice(id: "MF3mGyEYCl7XYWbV9V6O", name: "Elli", description: "Young & emotional", gender: "female"),
    ]

    static func voice(for id: String) -> ElevenLabsVoice {
        allVoices.first { $0.id == id } ?? allVoices[0]
    }
}

// MARK: - ElevenLabs REST TTS Client (no package dependency)

class ElevenLabsTTSClient {
    private let apiKey: String
    private let session = URLSession.shared

    init(apiKey: String) {
        self.apiKey = apiKey
    }

    /// Synthesize with optimized latency settings
    func synthesize(text: String, voiceId: String) async throws -> Data {
        // Use streaming endpoint for lower time-to-first-byte
        let url = URL(string: "https://api.elevenlabs.io/v1/text-to-speech/\(voiceId)/stream")!
        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.setValue("audio/mpeg", forHTTPHeaderField: "Accept")
        request.setValue(apiKey, forHTTPHeaderField: "xi-api-key")
        request.timeoutInterval = 15

        let body: [String: Any] = [
            "text": text,
            // Flash model — ~75% faster than multilingual_v2, still high quality
            "model_id": "eleven_flash_v2_5",
            "voice_settings": [
                "stability": 0.5,
                "similarity_boost": 0.75,
                "style": 0.0,
                "use_speaker_boost": true
            ],
            "optimize_streaming_latency": 3
        ]
        request.httpBody = try JSONSerialization.data(withJSONObject: body)

        let (data, response) = try await session.data(for: request)
        guard let httpResponse = response as? HTTPURLResponse, httpResponse.statusCode == 200 else {
            let statusCode = (response as? HTTPURLResponse)?.statusCode ?? 0
            let errorBody = String(data: data, encoding: .utf8) ?? "unknown"
            throw NSError(domain: "ElevenLabs", code: statusCode,
                         userInfo: [NSLocalizedDescriptionKey: "ElevenLabs API error \(statusCode): \(errorBody)"])
        }

        return data
    }
}

// MARK: - Audio Player for MP3 data

class AudioDataPlayer: NSObject, AVAudioPlayerDelegate {
    static let shared = AudioDataPlayer()
    private var player: AVAudioPlayer?
    private var completion: (() -> Void)?

    func play(data: Data, completion: @escaping () -> Void) {
        self.completion = completion

        do {
            let session = AVAudioSession.sharedInstance()
            // Keep the voice-chat session (glasses HFP) instead of
            // switching to .playback, which drops the glasses link.
            if session.category != .playAndRecord {
                try session.setCategory(.playback, mode: .spokenAudio, options: [.duckOthers])
                try session.setActive(true)
            }

            player = try AVAudioPlayer(data: data)
            player?.delegate = self
            player?.play()
        } catch {
            print("[AudioPlayer] Error: \(error)")
            completion()
        }
    }

    func stop() {
        player?.stop()
        player = nil
        completion?()
        completion = nil
    }

    func audioPlayerDidFinishPlaying(_ player: AVAudioPlayer, successfully flag: Bool) {
        Task { @MainActor in
            self.completion?()
            self.completion = nil
        }
    }
}

// MARK: - Speech Manager

@MainActor
class SpeechManager: NSObject, ObservableObject {
    @Published var transcribedText: String = ""
    @Published var isListening: Bool = false
    @Published var isSpeaking: Bool = false

    private let speechRecognizer = SFSpeechRecognizer(locale: Locale(identifier: "en-US"))
    private var recognitionRequest: SFSpeechAudioBufferRecognitionRequest?
    private var recognitionTask: SFSpeechRecognitionTask?
    private var audioEngine = AVAudioEngine()

    // TTS — ElevenLabs (direct REST, no package)
    private var elevenLabsClient: ElevenLabsTTSClient?
    private var elevenLabsVoiceId: String = "21m00Tcm4TlvDq8ikWAM" // Rachel default

    // Fallback TTS — Apple (if no ElevenLabs key)
    private let appleSynthesizer = AVSpeechSynthesizer()

    /// Words to bias recognition toward (the wake word).
    var contextualStrings: [String] = []

    // Pause detection
    private var silenceTimer: Timer?
    private var pauseThreshold: TimeInterval = 2.0
    var onSpeechPause: ((String) -> Void)?
    var onSpeechFinished: (() -> Void)?
    /// Recognition stopped by itself (error/timeout), not because speech was handled.
    var onRecognitionEnded: (() -> Void)?

    override init() {
        super.init()
        appleSynthesizer.delegate = self
    }

    // MARK: - Configuration

    func configureElevenLabs(apiKey: String, voiceId: String? = nil) {
        if !apiKey.isEmpty {
            elevenLabsClient = ElevenLabsTTSClient(apiKey: apiKey)
            if let voiceId { elevenLabsVoiceId = voiceId }
            let voice = ElevenLabsVoice.voice(for: elevenLabsVoiceId)
            print("[Speech] ElevenLabs TTS configured (voice: \(voice.name))")
        } else {
            elevenLabsClient = nil
            print("[Speech] No ElevenLabs key — using Apple TTS fallback")
        }
    }

    func setVoice(_ voiceId: String) {
        elevenLabsVoiceId = voiceId
        let voice = ElevenLabsVoice.voice(for: voiceId)
        print("[Speech] Voice changed to: \(voice.name)")
    }

    // MARK: - Authorization

    func requestAuthorization() async -> Bool {
        let status = await withCheckedContinuation { continuation in
            SFSpeechRecognizer.requestAuthorization { status in
                continuation.resume(returning: status)
            }
        }
        return status == .authorized
    }

    // MARK: - STT (Apple Speech — on-device)

    // The mic (audio engine + tap) stays on the whole time the app is connected; only the
    // recognition request starts and stops. While the phone is locked, iOS lets an app keep
    // recording but often refuses to start recording again, so the mic must never go off
    // between requests. While the reply is playing, buffers are simply dropped.
    private var micRunning = false
    private var engineObserver: NSObjectProtocol?

    /// What was heard before Apple's recognizer ended or finalized mid-request. Kept so a
    /// request isn't cut off: only a real pause (pauseThreshold of silence) ends it.
    private var carried = ""

    func startListening() throws {
        if isSpeaking { stopSpeaking() }
        endRecognition()
        carried = ""
        if !micRunning || !audioEngine.isRunning { try startMic() }
        beginRecognition()
        isListening = true
        transcribedText = ""
    }

    private func beginRecognition() {
        let request = SFSpeechAudioBufferRecognitionRequest()
        request.shouldReportPartialResults = true
        request.addsPunctuation = true
        request.contextualStrings = contextualStrings
        if speechRecognizer?.supportsOnDeviceRecognition == true {
            request.requiresOnDeviceRecognition = true
        }
        recognitionRequest = request

        recognitionTask = speechRecognizer?.recognitionTask(with: request) { [weak self] result, error in
            Task { @MainActor in
                guard let self, self.recognitionRequest === request else { return }
                if let result {
                    let heard = result.bestTranscription.formattedString
                    if self.transcribedText.isEmpty && !heard.isEmpty {
                        print("[Speech] Hearing: \"\(heard.prefix(40))\"")
                    }
                    self.transcribedText = [self.carried, heard].filter { !$0.isEmpty }.joined(separator: " ")
                    if !heard.isEmpty { self.resetSilenceTimer() }
                    if result.isFinal { self.continueAfterRecognizerStopped(reason: "final") }
                    return
                }
                if let error {
                    let ns = error as NSError
                    print("[Speech] Recognition ended: \(ns.domain) \(ns.code)")
                    if !self.transcribedText.trimmingCharacters(in: .whitespaces).isEmpty {
                        // Mid-request: keep what was said and keep listening.
                        self.continueAfterRecognizerStopped(reason: "error \(ns.code)")
                    } else {
                        // Apple ends recognition on its own after silence ("no speech").
                        // Tell the owner so it restarts while waiting for the wake word.
                        self.stopListening()
                        self.onRecognitionEnded?()
                    }
                }
            }
        }
    }

    /// Apple's recognizer finished a segment or stopped while the user may still be talking.
    /// Keep the words so far, start a fresh recognition on the same (still running) mic, and
    /// leave the silence timer running: the request ends only after a real pause.
    private func continueAfterRecognizerStopped(reason: String) {
        carried = transcribedText.trimmingCharacters(in: .whitespacesAndNewlines)
        endRecognition()
        print("[Speech] Recognizer \(reason) mid-request; continuing (\(carried.count) chars kept)")
        beginRecognition()
        if silenceTimer == nil { resetSilenceTimer() }
    }

    /// Turn the mic on: audio session, engine, and a tap that feeds whichever request is current.
    private func startMic() throws {
        stopMic()
        try? AudioSessionManager.shared.configureForVoiceChat()
        audioEngine.reset()

        let inputNode = audioEngine.inputNode
        // The node's actual format follows the route (iPhone mic 48 kHz, glasses HFP 16 kHz).
        let recordingFormat = inputNode.outputFormat(forBus: 0)
        guard recordingFormat.channelCount > 0, recordingFormat.sampleRate > 0 else {
            throw NSError(domain: "SpeechManager", code: -1,
                         userInfo: [NSLocalizedDescriptionKey: "Audio input not ready — try again"])
        }
        inputNode.installTap(onBus: 0, bufferSize: 4096, format: recordingFormat) { [weak self] buffer, _ in
            self?.recognitionRequest?.append(buffer)
        }
        audioEngine.prepare()
        try audioEngine.start()
        micRunning = true
        watchEngine()
        print("[Speech] Mic on (\(recordingFormat.sampleRate) Hz)")
    }

    private func stopMic() {
        if micRunning || audioEngine.isRunning {
            audioEngine.stop()
            audioEngine.inputNode.removeTap(onBus: 0)
        }
        micRunning = false
    }

    /// The engine stops itself when the audio route changes (glasses reconnect etc.).
    /// Bring the mic straight back so it's never off for long.
    private func watchEngine() {
        if let engineObserver { NotificationCenter.default.removeObserver(engineObserver) }
        engineObserver = NotificationCenter.default.addObserver(
            forName: .AVAudioEngineConfigurationChange, object: audioEngine, queue: .main
        ) { [weak self] _ in
            Task { @MainActor in
                guard let self else { return }
                print("[Speech] Audio route changed; restarting mic")
                self.micRunning = false
                do { try self.startMic() } catch { print("[Speech] Mic restart after route change failed: \(error.localizedDescription)") }
            }
        }
    }

    /// Throw away the audio engine and make a new one (last resort when the mic won't start).
    func rebuildAudioEngine() {
        stopListening()
        stopMic()
        audioEngine = AVAudioEngine()
        try? AVAudioSession.sharedInstance().setActive(true)
        print("[Speech] Rebuilt audio engine")
    }

    /// Stop recognizing. The mic itself keeps running (see above).
    func stopListening() {
        silenceTimer?.invalidate()
        silenceTimer = nil
        carried = ""
        endRecognition()
        isListening = false
    }

    /// Fully turn the mic off (disconnect, audio interruption).
    func shutdownMic() {
        stopListening()
        stopMic()
    }

    private func endRecognition() {
        recognitionRequest?.endAudio()
        recognitionRequest = nil
        recognitionTask?.cancel()
        recognitionTask = nil
    }

    private func resetSilenceTimer() {
        silenceTimer?.invalidate()
        silenceTimer = Timer.scheduledTimer(withTimeInterval: pauseThreshold, repeats: false) { [weak self] _ in
            Task { @MainActor in self?.handleSpeechPause() }
        }
    }

    private func handleSpeechPause() {
        let text = transcribedText.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !text.isEmpty else { return }
        stopListening()
        onSpeechPause?(text)
    }

    // MARK: - TTS

    func speak(_ text: String) {
        isSpeaking = true

        if let client = elevenLabsClient {
            speakWithElevenLabs(client, text: text)
        } else {
            speakWithApple(text)
        }
    }

    /// Short two-note tone: rising = "I'm listening", falling = "stopped listening".
    private var earconPlayer: AVAudioPlayer?
    func playEarcon(up: Bool = true) {
        playTones(up ? [660.0, 990.0] : [990.0, 660.0], duration: 0.09, gap: 0)
    }

    /// "Got it, working on it": two quick taps at one pitch, after you stop talking and the request is sent.
    func playSentEarcon() {
        playTones([1175.0, 1175.0], duration: 0.05, gap: 0.06)
    }

    private func playTones(_ freqs: [Double], duration dur: Double, gap: Double) {
        let rate = 16000
        var pcm = [Int16]()
        for (k, f) in freqs.enumerated() {
            if k > 0 && gap > 0 { pcm.append(contentsOf: [Int16](repeating: 0, count: Int(Double(rate) * gap))) }
            let n = Int(Double(rate) * dur)
            for i in 0..<n {
                let env = min(1, Double(min(i, n - i)) / 160)
                pcm.append(Int16(sin(2 * .pi * f * Double(i) / Double(rate)) * 9000 * env))
            }
        }
        var d = Data()
        func u32(_ v: UInt32) { var x = v.littleEndian; d.append(Data(bytes: &x, count: 4)) }
        func u16(_ v: UInt16) { var x = v.littleEndian; d.append(Data(bytes: &x, count: 2)) }
        d.append(contentsOf: Array("RIFF".utf8)); u32(UInt32(36 + pcm.count * 2)); d.append(contentsOf: Array("WAVEfmt ".utf8))
        u32(16); u16(1); u16(1); u32(UInt32(rate)); u32(UInt32(rate * 2)); u16(2); u16(16)
        d.append(contentsOf: Array("data".utf8)); u32(UInt32(pcm.count * 2))
        pcm.withUnsafeBytes { d.append(contentsOf: $0) }
        earconPlayer = try? AVAudioPlayer(data: d)
        earconPlayer?.volume = 0.6
        earconPlayer?.play()
    }

    func stopSpeaking() {
        AudioDataPlayer.shared.stop()
        appleSynthesizer.stopSpeaking(at: .immediate)
        isSpeaking = false
    }

    /// Play TTS audio from a remote URL (used in channel mode where server generates TTS)
    func playRemoteAudio(url: URL, completion: @escaping () -> Void) {
        isSpeaking = true
        Task {
            do {
                let (data, response) = try await URLSession.shared.data(from: url)
                guard let http = response as? HTTPURLResponse, http.statusCode == 200 else {
                    print("[Speech] Remote audio fetch failed")
                    await MainActor.run { self.isSpeaking = false }
                    completion()
                    return
                }
                print("[Speech] Playing remote audio: \(data.count) bytes from \(url.lastPathComponent)")
                AudioDataPlayer.shared.play(data: data) { [weak self] in
                    Task { @MainActor in
                        self?.isSpeaking = false
                        print("[Speech] Remote audio playback finished")
                    }
                    completion()
                }
            } catch {
                print("[Speech] Remote audio error: \(error)")
                await MainActor.run { self.isSpeaking = false }
                completion()
            }
        }
    }

    private func speakWithElevenLabs(_ client: ElevenLabsTTSClient, text: String) {
        Task {
            do {
                let voiceName = ElevenLabsVoice.voice(for: elevenLabsVoiceId).name
                print("[Speech] ElevenLabs: synthesizing (voice: \(voiceName))...")
                let audioData = try await client.synthesize(text: text, voiceId: elevenLabsVoiceId)
                print("[Speech] ElevenLabs: received \(audioData.count) bytes, playing...")

                AudioDataPlayer.shared.play(data: audioData) { [weak self] in
                    Task { @MainActor in
                        self?.isSpeaking = false
                        self?.onSpeechFinished?()
                        print("[Speech] ElevenLabs playback finished")
                    }
                }
            } catch {
                print("[Speech] ElevenLabs error: \(error.localizedDescription)")
                print("[Speech] Falling back to Apple TTS...")
                speakWithApple(text)
            }
        }
    }

    private func speakWithApple(_ text: String) {
        let utterance = AVSpeechUtterance(string: text)
        utterance.voice = AVSpeechSynthesisVoice(language: "en-US")
        utterance.rate = AVSpeechUtteranceDefaultSpeechRate

        // Best downloaded en-US voice: Premium, else Enhanced, else the system default.
        if let better = AVSpeechSynthesisVoice.speechVoices()
            .filter({ $0.language == "en-US" && $0.quality != .default })
            .max(by: { $0.quality.rawValue < $1.quality.rawValue }) {
            utterance.voice = better
        }

        appleSynthesizer.speak(utterance)
    }

    func setPauseThreshold(_ threshold: TimeInterval) {
        pauseThreshold = threshold
    }
}

// MARK: - AVSpeechSynthesizerDelegate (Apple TTS fallback)

extension SpeechManager: AVSpeechSynthesizerDelegate {
    nonisolated func speechSynthesizer(_ synthesizer: AVSpeechSynthesizer, didFinish utterance: AVSpeechUtterance) {
        Task { @MainActor in
            self.isSpeaking = false
            self.onSpeechFinished?()
        }
    }

    nonisolated func speechSynthesizer(_ synthesizer: AVSpeechSynthesizer, didCancel utterance: AVSpeechUtterance) {
        Task { @MainActor in self.isSpeaking = false }
    }
}


