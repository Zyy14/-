//
//  KoNWMonitor.swift
//  Runner
//
//  Created by Refactor on 2026/05/28.
//

import Foundation
import Network

public class KoNWMonitor {
    private let ko_monitor = NWPathMonitor()
    private let ko_queue = DispatchQueue(label: "com.ko.network.monitor")
    private(set) var ko_netReachable = false
    var ko_onStatusChange: ((Bool) -> Void)?

    /// 判断路径是否可达并更新状态
    private func ko_applyPath(_ path: NWPath) {
        let satisfied = path.status == .satisfied
        ko_netReachable = satisfied
        ko_notifyReachability(satisfied)
    }

    /// 在主线程触发状态变更回调
    private func ko_notifyReachability(_ reachable: Bool) {
        DispatchQueue.main.async { [weak self] in
            self?.ko_onStatusChange?(reachable)
        }
    }

    func ko_startMonitoring() {
        ko_monitor.pathUpdateHandler = { [weak self] path in
            guard let self = self else { return }
            self.ko_applyPath(path)
        }
        ko_monitor.start(queue: ko_queue)
    }

    func ko_stopMonitoring() {
        ko_monitor.cancel()
    }

    func ko_checkOnce(completion: @escaping (Bool) -> Void) {
        let probe = NWPathMonitor()
        let queue = DispatchQueue(label: "com.ko.network.check")
        probe.pathUpdateHandler = { path in
            let result = path.status == .satisfied
            probe.cancel()
            DispatchQueue.main.async { completion(result) }
        }
        probe.start(queue: queue)
    }
}
