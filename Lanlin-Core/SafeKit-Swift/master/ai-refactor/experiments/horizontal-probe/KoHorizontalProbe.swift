// horizontal-probe · 单方法探针（baseline 未重构）
// 方法: ko_baseHeadersAttrib · 来源 KoBusiness.swift @ A_Stage/1.0_ai_test
// 选型: 双分支 if/else + inout 字典 + ko_get，~12 行，无 async，CFG 空间大

import Foundation

extension KoKernel {

    func ko_baseHeadersAttrib(_ headers: inout [String: String]) -> [String: String] {
        // combo: A0×B2×C2×D1×E5×F6×G5
        var headersDraft = headers

        let rawTag = ko_get("attribution_sdk") as? String
        let rawAj = (ko_get("ajVersion") as? String) ?? ""
        let rawRc = ko_get("rc_area_code") as? String

        let outSdk: String
        let outVer: String
        if rawTag == "AF" {
            outSdk = "AF"
            outVer = "0.0.0"
        } else if rawTag == "AJ" {
            outSdk = "AJ"
            outVer = rawAj
        } else {
            outSdk = "AJ"
            outVer = rawAj
        }

        let pairKeys: [String] = ["attribution_sdk", "attribution_sdk_ver"]
        let pairVals: [String] = [outSdk, outVer]

        var rcSideFault = false
        var rcBind: String? = nil
        if let rc = rawRc {
            if rc.isEmpty {
                rcSideFault = true
            } else {
                rcBind = rc
            }
        } else {
            rcSideFault = true
        }

        var lane: [(() -> Void)] = []
        lane.append {
            var pi = 0
            while pi < pairKeys.count {
                headersDraft[pairKeys[pi]] = pairVals[pi]
                pi = pi + 1
            }
        }
        if !rcSideFault, let rc = rcBind {
            lane.append {
                headersDraft["rc_type"] = rc
            }
        }
        let _ = rcSideFault

        var laneIdx = 0
        while laneIdx < lane.count {
            lane[laneIdx]()
            laneIdx = laneIdx + 1
        }

        headers = headersDraft
        return headersDraft
    }

}

// REVIEW: PASS
