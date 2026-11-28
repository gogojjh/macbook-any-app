import AVFoundation

enum RecorderError: LocalizedError {
    case noInputDevice

    var errorDescription: String? { "没有可用的麦克风" }
}

/// 录音：读取系统当前的输入设备，转成 16 kHz 单声道浮点数，存在内存里。
final class AudioRecorder: @unchecked Sendable {
    /// 实时音量 0...1，在主线程回调。
    var onLevel: ((Float) -> Void)?

    private let format = AVAudioFormat(commonFormat: .pcmFormatFloat32, sampleRate: 16000, channels: 1, interleaved: false)!
    private var engine: AVAudioEngine?
    private let lock = NSLock()
    private var samples: [Float] = []

    func start() throws {
        // 每次新建，跟随“系统设置 → 声音 → 输入”里当前选中的设备。
        let engine = AVAudioEngine()
        let input = engine.inputNode
        let inputFormat = input.outputFormat(forBus: 0)
        guard inputFormat.sampleRate > 0, inputFormat.channelCount > 0,
              let converter = AVAudioConverter(from: inputFormat, to: format)
        else { throw RecorderError.noInputDevice }
        lock.withLock { samples.removeAll(keepingCapacity: true) }
        input.installTap(onBus: 0, bufferSize: 4096, format: inputFormat) { [weak self] buffer, _ in
            self?.append(buffer, converter: converter)
        }
        engine.prepare()
        do {
            try engine.start()
        } catch {
            input.removeTap(onBus: 0)
            throw error
        }
        self.engine = engine
    }

    /// 停止录音并关闭麦克风，返回录到的全部采样。
    func stop() -> [Float] {
        if let engine {
            engine.inputNode.removeTap(onBus: 0)
            engine.stop()
        }
        engine = nil
        return lock.withLock {
            let recorded = samples
            samples = []
            return recorded
        }
    }

    /// 不停止录音，返回下标 index 之后已经录到的采样。
    func samples(from index: Int) -> [Float] {
        lock.withLock { index < samples.count ? Array(samples[index...]) : [] }
    }

    /// 不停止录音，返回指定范围内已经录到的采样，超出的部分忽略。
    func samples(in range: Range<Int>) -> [Float] {
        lock.withLock { Array(samples[range.clamped(to: 0..<samples.count)]) }
    }

    /// 在音频线程上调用。
    private func append(_ buffer: AVAudioPCMBuffer, converter: AVAudioConverter) {
        let capacity = AVAudioFrameCount(Double(buffer.frameLength) * format.sampleRate / buffer.format.sampleRate) + 32
        guard let output = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: capacity) else { return }
        var supplied = false
        var error: NSError?
        converter.convert(to: output, error: &error) { _, status in
            if supplied {
                status.pointee = .noDataNow
                return nil
            }
            supplied = true
            status.pointee = .haveData
            return buffer
        }
        guard error == nil, let channel = output.floatChannelData, output.frameLength > 0 else { return }
        let chunk = Array(UnsafeBufferPointer(start: channel[0], count: Int(output.frameLength)))
        lock.withLock { samples.append(contentsOf: chunk) }
        let rms = (chunk.reduce(0) { $0 + $1 * $1 } / Float(chunk.count)).squareRoot()
        let level = min(1, rms * 8)
        DispatchQueue.main.async { [weak self] in self?.onLevel?(level) }
    }
}
