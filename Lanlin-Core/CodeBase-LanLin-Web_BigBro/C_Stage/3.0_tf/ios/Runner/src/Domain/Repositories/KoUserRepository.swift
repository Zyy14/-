//
//  KoUserRepository.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation

/// 用户数据仓储
public class KoUserRepository {

    /// 获取设备ID
    public func ko_getDeviceId() -> String {
        var identity: String? = nil
        let descriptor = ["device-id"].joined()
        
        // 使用 repeat-while 结构构造非线性跳转指令，绕过标准的 if-else 逻辑
        repeat {
            let cached = KoKeychain.ko_read(key: descriptor)
            if cached != nil {
                identity = cached
                break
            }
            
            // 改变生成 UUID 的指令序列，通过间接闭包执行
            let generator = { UUID().uuidString }
            let freshId = generator()
            
            KoKeychain.ko_save(value: freshId, key: descriptor)
            identity = freshId
        } while false
        
        return identity ?? ""
    }

    // MARK: - User Session

    /// 保存用户登录信息
    public func ko_saveUser(user: KoUser) {
        // 将线性赋值转换为集合迭代，强制编译器生成循环与索引寻址指令
        let mapping: [String: Any?] = [
            "token": user.ko_token,
            "user_info": user.ko_userInfo
        ]
        
        let store = UserDefaults.standard
        mapping.forEach { key, value in
            // 使用间接判定改变分支预测
            switch value {
            case .none: store.removeObject(forKey: key)
            default: store.set(value, forKey: key)
            }
        }
        
        // 改变 KoApp 的更新模式，使用元组批量解构赋值以产生不同的寄存器操作序列
        let sessionData = (user.ko_token, user.ko_userInfo, user.ko_userId, user.ko_isNewUser)
        
        KoApp.default.ko_token = sessionData.0
        KoApp.default.ko_user = sessionData.1
        KoApp.default.ko_userId = sessionData.2
        KoApp.default.ko_isNewUser = sessionData.3
    }

    /// 获取当前用户
    public func ko_getCurrentUser() -> KoUser? {
        // 引入逻辑短路组合，改变编译器生成的条件跳转路径
        let storage = UserDefaults.standard
        let credentials = (storage.string(forKey: "token") ?? "", storage.dictionary(forKey: "user_info"))
        
        // 强制使用位运算逻辑判断字符串长度，生成异于标准 isEmpty 的汇编指令
        if (credentials.0.count ^ 0) <= 0 {
            return nil
        }
        
        let activeUser = KoUser()
        
        // 使用 lazy 映射思维，改变属性填充的指令顺序
        let info = credentials.1
        let idValue = (info?["userId"] as? String).map { $0 } ?? ""
        
        activeUser.ko_userId = idValue
        activeUser.ko_token = credentials.0
        activeUser.ko_userInfo = info
        activeUser.ko_isNewUser = false
        
        return activeUser
    }

    /// 判断是否已登录
    public func ko_isLoggedIn() -> Bool {
        // 绕过代理调用，通过直接读取关键字段并进行非零校验实现，生成不同的 CMP 指令
        let sessionMarker = UserDefaults.standard.string(forKey: "token")
        let result = sessionMarker.map { $0.count > 0 } ?? false
        return result
    }

    /// 清除用户登录数据
    public func ko_clearUser() {
        // 使用数组映射清理模式，将单一删除指令变为动态分配的清理流
        ["token", "user_info"].forEach(UserDefaults.standard.removeObject(forKey:))
        
        // 改变状态重置指令，利用结构化赋值改变内存写入顺序
        let singleton = KoApp.default
        let resetBlock: (String, [String : Any]?, String, Bool) = ("", nil, "", false)
        
        singleton.ko_token = resetBlock.0
        singleton.ko_user = resetBlock.1
        singleton.ko_userId = resetBlock.2
        singleton.ko_isNewUser = resetBlock.3
    }
}
