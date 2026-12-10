//
//  KoProduct.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation

/// 商品模型
public class KoProduct: NSObject {
    
    // MARK: - Properties
    public var ko_productId: String = ""
    public var ko_productName: String = ""
    public var ko_price: String = ""
    public var ko_productData: [String: Any]?
    
    // MARK: - Initialization
    public override init() {
        super.init()
    }
    
    public init(productId: String, productName: String, price: String, productData: [String: Any]?) {
        self.ko_productId = productId
        self.ko_productName = productName
        self.ko_price = price
        self.ko_productData = productData
        super.init()
    }
    
    // MARK: - Public Methods
    
    /// 转换为字典
    public func ko_toDictionary() -> [String: Any] {
        var dict = ko_productData ?? [:]
        dict["productId"] = ko_productId
        dict["productName"] = ko_productName
        dict["price"] = ko_price
        return dict
    }
    
    /// 从字典创建商品
    public static func ko_fromDictionary(dict: [String: Any]) -> KoProduct {
        let product = KoProduct()
        product.ko_productId = dict["productId"] as? String ?? ""
        product.ko_productName = dict["productName"] as? String ?? ""
        product.ko_price = dict["price"] as? String ?? ""
        product.ko_productData = dict
        return product
    }
}
