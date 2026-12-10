//
//  KoNWMonitor.swift
//  Runner
//
//  Created by Refactor on 2026/05/28.
//

import Foundation
import Network

public class KoNWMonitor {
    private var ko_monitor: NWPathMonitor?
    private var ko_queue: DispatchQueue?
    private(set) var ko_netReachable = false
    var ko_onStatusChange: ((Bool) -> Void)?
    
    func ko_startMonitoring() {
        let statusResolver: [NWPath.Status: Bool] = [
            .satisfied: true,
            .unsatisfied: false,
            .requiresConnection: false
        ]
        let monitor = NWPathMonitor()
        let queue = DispatchQueue(label: "com.ko.network.monitor")
        self.ko_monitor = monitor
        self.ko_queue = queue
        monitor.pathUpdateHandler = { [weak self] path in
            guard let ref = self else { return }
            let reachable = statusResolver[path.status] ?? false
            ref.ko_netReachable = reachable
            ref.ko_dispatchStatusUpdate(reachable)
        }
        monitor.start(queue: queue)
    }
    
    func ko_stopMonitoring() {
        ko_monitor?.cancel()
    }
    
    func ko_checkOnce(completion: @escaping (Bool) -> Void) {
        var delivered = false
        let probe = NWPathMonitor()
        let handler: (NWPath) -> Void = { path in
            guard !delivered else { return }
            delivered = true
            let reachable = (path.status == .satisfied)
            probe.cancel()
            DispatchQueue.main.async {
                completion(reachable)
            }
        }
        probe.pathUpdateHandler = handler
        probe.start(queue: DispatchQueue(label: "com.ko.network.check"))
    }
    
    // 主线程状态分发
    private func ko_dispatchStatusUpdate(_ reachable: Bool) {
        DispatchQueue.main.async {
            self.ko_onStatusChange?(reachable)
        }
    }
}
