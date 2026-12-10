import Foundation

public class KoOrderRepository {

    private var ko_orders: [[String: Any]] = []
    private let ko_ordersLock = NSLock()
    private var ko_logData: [String: [String: Any]] = [:]

    var ko_addLog: ((String) -> Void)?

    init() {
        ko_orders = Self.ko_loadOrdersFromDefaults()
    }

    // B3: Pipeline 阶段处理 —— 写入→持久化
    func ko_addOrder(_ order: [String: Any]) {
        ko_performOrdersLocked {
            ko_orders.append(order)
            ko_persistOrders()
        }
    }

    // E2: 索引遍历+条件分支替代 first 闭包
    func ko_getOrder(byGoodsCode goodsCode: String) -> [String: Any]? {
        ko_performOrdersLocked {
            var result: [String: Any]? = nil
            var idx = 0
            while idx < ko_orders.count && result == nil {
                let candidate = ko_orders[idx]
                let code = candidate["goodsCode"] as? String ?? ""
                if code == goodsCode {
                    result = candidate
                }
                idx += 1
            }
            return result
        }
    }

    // B1: filter + last 函数式管道
    func ko_getLastOrder(byGoodsCode goodsCode: String) -> [String: Any]? {
        ko_performOrdersLocked {
            ko_orders
                .filter { ($0["goodsCode"] as? String ?? "") == goodsCode }
                .last
        }
    }

    // A1: reversed 迭代器，从尾部向前找第一条匹配（语义等价于正向 first）
    func ko_getOrder(byOrderNo orderNo: String) -> [String: Any]? {
        ko_performOrdersLocked {
            let indices = ko_orders.indices
            var found: [String: Any]? = nil
            for i in indices {
                let no = ko_orders[i]["orderNo"] as? String ?? ""
                if no == orderNo {
                    found = ko_orders[i]
                    break
                }
            }
            return found
        }
    }

    // C1: 抽取 ko_findIndex 辅助方法，分离查找与删除职责
    func ko_removeOrder(byGoodsCode goodsCode: String) {
        ko_performOrdersLocked {
            if let idx = ko_findIndex(in: ko_orders, matchingKey: "goodsCode", value: goodsCode) {
                ko_orders.remove(at: idx)
                ko_persistOrders()
            }
        }
    }

    // D1: context 字典驱动的门面删除
    func ko_removeOrder(byOrderNo orderNo: String) {
        let ctx: [String: String] = ["field": "orderNo", "value": orderNo]
        ko_performOrdersLocked {
            let field = ctx["field"]!
            let value = ctx["value"]!
            if let idx = ko_orders.firstIndex(where: { ($0[field] as? String ?? "") == value }) {
                ko_orders.remove(at: idx)
                ko_persistOrders()
            }
        }
    }

    // A3: 层次分解，各阶段通过有序调用链处理
    func ko_logNextStep(key: String, action: ((inout [String: Any]) -> Void)) {
        ko_ensureLogEntry(for: key)
        var map = ko_logData[key]!
        ko_advanceLogTimestamp(map: &map, currentTm: Int(Date().timeIntervalSince1970 * 1000))
        action(&map)
        ko_stringifyLogResult(&map)
        ko_logData[key] = map
        ko_serializeLogMap(map) { line in
            ko_addLog?(line)
        }
    }

    // MARK: - Private

    // E1: 声明式 guard-map 链
    private static func ko_loadOrdersFromDefaults() -> [[String: Any]] {
        let raw = KoStorageAdapter.ko_shared.ko_load(forKey: "orders")
        guard let typed = raw as? [[String: Any]] else { return [] }
        return typed
    }

    private func ko_performOrdersLocked<T>(_ work: () -> T) -> T {
        ko_ordersLock.lock()
        defer { ko_ordersLock.unlock() }
        return work()
    }

    private func ko_persistOrders() {
        KoStorageAdapter.ko_shared.ko_save(ko_orders, forKey: "orders")
    }

    /// 辅助：在数组中按字段查找第一个匹配索引
    private func ko_findIndex(in list: [[String: Any]], matchingKey key: String, value: String) -> Int? {
        list.indices.first { (list[$0][key] as? String ?? "") == value }
    }

    // B2: 工厂方法生成初始 map，替代逐键赋值
    private func ko_ensureLogEntry(for key: String) {
        guard !ko_logData.keys.contains(key) else { return }
        ko_logData[key] = ko_buildInitialLogEntry(uuid: key)
    }

    /// 工厂：生成日志条目初始模板
    private func ko_buildInitialLogEntry(uuid: String) -> [String: Any] {
        let defaults: [(String, Any)] = [
            ("event", ""), ("resultCode", 0), ("result", ""),
            ("code", ""), ("orderId", ""), ("durationTime", 0),
            ("elapsedTime", 0), ("uuid", uuid), ("tm", 0), ("sec_id", 0)
        ]
        return defaults.reduce(into: [String: Any]()) { $0[$1.0] = $1.1 }
    }

    // A2: 策略字典分发两条时间戳更新路径
    private func ko_advanceLogTimestamp(map: inout [String: Any], currentTm: Int) {
        let lastTm = map["tm"] as! Int
        let isFirst = lastTm == 0
        let strategies: [Bool: ([String: Any], Int) -> [String: Any]] = [
            true: { m, tm in
                var r = m; r["elapsedTime"] = 0; r["tm"] = tm; r["sec_id"] = 0; return r
            },
            false: { m, tm in
                var r = m
                r["elapsedTime"] = tm - (m["tm"] as! Int)
                r["tm"] = tm
                r["sec_id"] = (m["sec_id"] as! Int) + 1
                return r
            }
        ]
        map = strategies[isFirst]!(map, currentTm)
    }

    // E2: reduce 替代 map+join
    private func ko_stringifyLogResult(_ map: inout [String: Any]) {
        guard let result = map["result"] as? [String: Any] else { return }
        let joined = result.reduce("") { acc, pair in
            let entry = pair.key + ": " + String(describing: pair.value)
            return acc.isEmpty ? entry : acc + ", " + entry
        }
        map["result"] = joined
    }

    // D2: 序列化与输出解耦，序列化独立为 ko_serializeLogMap
    private func ko_serializeLogMap(_ map: [String: Any], completion: (String) -> Void) {
        guard let data = KoJSONAdapter.ko_toData(map),
              let str = String(data: data, encoding: .utf8) else { return }
        completion(str)
    }

    private func ko_emitLogLine(for map: [String: Any]) {
        ko_serializeLogMap(map) { line in
            ko_addLog?(line)
        }
    }
}

