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

    private lazy var ko_pathEvaluator: (NWPath) -> Bool = { path in
        return path.status == .satisfied
    }

    func ko_startMonitoring() {
        ko_monitor.pathUpdateHandler = { [weak self] path in
            guard let self = self else { return }
            var context: [String: Any] = [:]
            context["reachable"] = self.ko_pathEvaluator(path)
            let reachable = (context["reachable"] as? Bool) ?? false
            self.ko_netReachable = reachable
            DispatchQueue.main.async {
                self.ko_onStatusChange?(reachable)
            }
        }
        ko_monitor.start(queue: ko_queue)
    }

    func ko_stopMonitoring() {
        ko_monitor.cancel()
    }

    func ko_checkOnce(completion: @escaping (Bool) -> Void) {
        var didDeliver = false
        let evaluator = ko_pathEvaluator
        let deliver: (Bool) -> Void = { result in
            DispatchQueue.main.async {
                completion(result)
            }
        }
        let tempMonitor = NWPathMonitor()
        tempMonitor.pathUpdateHandler = { path in
            guard !didDeliver else { return }
            didDeliver = true
            let reachable = evaluator(path)
            tempMonitor.cancel()
            deliver(reachable)
        }
        tempMonitor.start(queue: DispatchQueue(label: "com.ko.network.check"))
    }
}
