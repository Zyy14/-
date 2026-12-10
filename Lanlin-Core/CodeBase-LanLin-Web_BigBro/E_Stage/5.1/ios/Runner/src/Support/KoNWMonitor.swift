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
    
    private var ko_statusResolver: ((NWPath.Status) -> Bool) = { status in
        switch status {
        case .satisfied:
            return true
        case .unsatisfied, .requiresConnection:
            return false
        @unknown default:
            return false
        }
    }
    
    func ko_startMonitoring() {
        let resolver = ko_statusResolver
        ko_monitor.pathUpdateHandler = { [weak self] path in
            let reachable = resolver(path.status)
            guard let ref = self else { return }
            ref.ko_netReachable = reachable
            DispatchQueue.main.async {
                ref.ko_onStatusChange?(reachable)
            }
        }
        ko_monitor.start(queue: ko_queue)
    }
    
    func ko_stopMonitoring() {
        ko_monitor.cancel()
    }
    
    func ko_checkOnce(completion: @escaping (Bool) -> Void) {
        var delivered = false
        let safeDeliver: (Bool) -> Void = { result in
            guard !delivered else { return }
            delivered = true
            completion(result)
        }
        let probe = NWPathMonitor()
        let lane = DispatchQueue(label: "com.ko.network.check")
        probe.pathUpdateHandler = { path in
            let satisfied = (path.status == .satisfied)
            probe.cancel()
            DispatchQueue.main.async {
                safeDeliver(satisfied)
            }
        }
        probe.start(queue: lane)
    }
}
