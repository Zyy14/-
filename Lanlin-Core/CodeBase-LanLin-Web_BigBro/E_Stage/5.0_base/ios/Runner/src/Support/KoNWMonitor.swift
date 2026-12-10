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
    
    func ko_startMonitoring() {
        ko_monitor.pathUpdateHandler = { [weak self] path in
            guard let self = self else { return }
            let reachable = (path.status == .satisfied)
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
        let tempMonitor = NWPathMonitor()
        let tempQueue = DispatchQueue(label: "com.ko.network.check")
        tempMonitor.pathUpdateHandler = { path in
            let reachable = (path.status == .satisfied)
            tempMonitor.cancel()
            DispatchQueue.main.async {
                completion(reachable)
            }
        }
        tempMonitor.start(queue: tempQueue)
    }
}
