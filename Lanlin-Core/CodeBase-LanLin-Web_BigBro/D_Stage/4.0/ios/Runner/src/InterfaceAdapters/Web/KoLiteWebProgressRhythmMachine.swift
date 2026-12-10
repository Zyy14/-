//
//  KoLiteWebProgressRhythmMachine.swift
//  Runner
//
//  首屏合成进度 + `estimatedProgress` 融合与隐藏节奏，独立于 VC，避免与常见 Timer-in-VC 写法雷同。
//

import UIKit

final class KoLiteWebProgressRhythmMachine {

    private weak var ko_progressBar: UIProgressView?
    private var ko_pulseTimer: Timer?
    private var ko_laneHideToken: DispatchWorkItem?
    private var ko_originTick: Date?
    private var ko_finishedOpeningBeat = false

    init(progressBar: UIProgressView) {
        ko_progressBar = progressBar
    }

    func ko_beginSyntheticRamp() {
        ko_pulseTimer?.invalidate()
        ko_pulseTimer = nil
        ko_laneHideToken?.cancel()
        ko_laneHideToken = nil
        ko_originTick = Date()
        ko_finishedOpeningBeat = false
        ko_progressBar?.progress = 0

        ko_pulseTimer = Timer.scheduledTimer(withTimeInterval: 0.1, repeats: true) { [weak self] timer in
            guard let self = self else {
                timer.invalidate()
                return
            }
            guard let startTime = self.ko_originTick else {
                timer.invalidate()
                return
            }
            guard let bar = self.ko_progressBar else {
                timer.invalidate()
                return
            }

            let elapsed = Date().timeIntervalSince(startTime)

            if elapsed >= 1.0 {
                if bar.progress < 0.2 {
                    bar.setProgress(0.2, animated: true)
                }
                self.ko_finishedOpeningBeat = true
                timer.invalidate()
                self.ko_pulseTimer = nil
            } else {
                let progress = Float(elapsed / 1.0) * 0.2
                if bar.progress < progress {
                    bar.setProgress(progress, animated: false)
                }
            }
        }
    }

    func ko_mergeEngineProgress(_ progress: Float) {
        guard let bar = ko_progressBar else { return }
        if progress >= 1.0 {
            ko_finalizeStripeThenRetireSoon()
        } else if ko_finishedOpeningBeat {
            if bar.progress < progress {
                bar.setProgress(progress, animated: true)
            }
        } else {
            let capped = min(progress, 0.3)
            if bar.progress < capped {
                bar.setProgress(capped, animated: true)
            }
        }
    }

    func ko_finalizeStripeThenRetireSoon() {
        ko_laneHideToken?.cancel()
        ko_progressBar?.setProgress(1.0, animated: false)
        let workItem = DispatchWorkItem { [weak self] in
            self?.ko_progressBar?.isHidden = true
        }
        ko_laneHideToken = workItem
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.3, execute: workItem)
    }

    func ko_rewindForNewNavigation() {
        ko_laneHideToken?.cancel()
        ko_laneHideToken = nil
        ko_progressBar?.isHidden = false
        ko_progressBar?.progress = 0
        ko_beginSyntheticRamp()
    }

    func ko_dismantle() {
        ko_pulseTimer?.invalidate()
        ko_pulseTimer = nil
        ko_laneHideToken?.cancel()
        ko_laneHideToken = nil
    }
}
