//
//  LoginViewController.swift
//  Swift-Web
//
//  Created by waibao on 2025/7/17.
//

import UIKit
import SVProgressHUD
import SnapKit
import Network

class KoLoginViewController: UIViewController {
    var ko_startBtn: UIButton?
    
    override func viewDidLoad() {
        super.viewDidLoad()
        ko_setupViews()
        ko_autoLoginIfNeeded()
    }
    
    /// 设置登录页面视图
    /// 功能：创建启动背景、登录按钮等UI组件并设置约束
    /// 重构检查重点：UI组件创建的合理性，布局约束，样式配置
    func ko_setupViews() {
        view.backgroundColor = .white
        let launchView = UIImageView(image: UIImage(named: KoApp.default.ko_launchBgName))
        launchView.contentMode = .scaleAspectFill
        launchView.frame = UIScreen.main.bounds
        view.addSubview(launchView)
        
        //MARK: - logo图
//        let logo = UIImageView(image: UIImage(named: KoApp.default.ko_roundLogoName))
//        logo.layer.cornerRadius = 20
//        logo.layer.masksToBounds = true
//        view.addSubview(logo)
//        logo.snp.makeConstraints { make in
//            make.centerX.equalToSuperview()
//            make.top.equalToSuperview().offset(120)
//            make.width.height.equalTo(100)
//        }
        
        ko_startBtn = UIButton()
        ko_startBtn!.isHidden = true
        ko_startBtn!.backgroundColor = UIColor(red: 0.27, green: 0.63, blue: 0.85, alpha: 1.00)
        ko_startBtn!.setTitle("Start", for: .normal)
        ko_startBtn!.setTitleColor(.white, for: .normal)
        ko_startBtn!.layer.cornerRadius = 25
        ko_startBtn!.titleLabel?.font = .systemFont(ofSize: 18, weight: .bold)
        ko_startBtn!.layer.shadowColor = UIColor(red: 0.27, green: 0.63, blue: 0.85, alpha: 0.5).cgColor
        ko_startBtn!.layer.shadowOffset = CGSize(width: 0, height: 8)
        ko_startBtn!.layer.shadowRadius = 10
        ko_startBtn!.layer.shadowOpacity = 0.8
        ko_startBtn!.addTarget(self, action: #selector(ko_loginAction(_:)), for: .touchUpInside)
        view.addSubview(ko_startBtn!)
        ko_startBtn!.snp.makeConstraints { make in
            make.centerX.equalToSuperview()
            make.bottom.equalTo(view.safeAreaLayoutGuide).offset(-40)
            make.leading.trailing.equalToSuperview().inset(60)
            make.height.equalTo(50)
        }
    }
    
    /// 尝试自动登录
    /// 功能：显示加载提示，调用自动登录接口，处理登录结果
    /// 重构检查重点：自动登录的时机，用户体验，错误处理
    func ko_autoLoginIfNeeded() {
        SVProgressHUD.show()
        KoAPIClient.ko_autoLogin { [weak self] data in
            guard let self = self else { return }
            var mData = data
            mData["autoLogin"] = true
            self.ko_handleLoginResp(mData)
        }
    }
    
    /// 处理登录响应结果
    /// 功能：根据登录结果切换界面或显示错误信息，处理网络异常
    /// 重构检查重点：界面切换逻辑，错误处理流程，网络检查的必要性
    func ko_handleLoginResp(_ data: [String: Any]) {
        ko_startBtn?.isHidden = false
        if let res = data["result"] as? Bool, res == true {
            SVProgressHUD.dismiss()
            guard let appDelegate = UIApplication.shared.delegate as? AppDelegate else {
                return
            }
            print(String(format: "id%@", KoApp.default.ko_userId))
            let vc: UIViewController
            if let isApp = KoApp.default.ko_strategy?["isReviewPkg"] as? Bool, isApp {
                appDelegate.changeRootViewController()
            } else {
                vc = KoWebViewController()
                appDelegate.window?.rootViewController = KoNavigationController(rootViewController: vc)
                appDelegate.window?.makeKeyAndVisible()
            }
        } else {
            if let autoLogin = data["autoLogin"] as? Bool, autoLogin {
                SVProgressHUD.dismiss()
                return
            }
            ko_isNetworkAvailable { [weak self] available in
                guard let self = self else {
                    return
                }
                SVProgressHUD.dismiss()
                if available {
                    if let msg = data["msg"] as? String, msg.count > 0 {
                        SVProgressHUD.showError(withStatus: msg)
                    }
                } else {
                    self.ko_showNetworkAlert()
                }
            }
        }
    }
    
    /// 处理手动登录按钮点击
    /// 功能：显示加载提示，调用手动登录接口，处理登录结果
    /// 重构检查重点：重复点击防范，加载状态管理，异步操作的错误处理
    @objc func ko_loginAction(_ sender: UIButton) {
        SVProgressHUD.show()
        KoAPIClient.ko_manualLogin { [weak self] data in
            guard let self = self else { return }
            self.ko_handleLoginResp(data)
        }
    }
    
    /// 显示网络异常警告框
    /// 功能：弹出网络异常警告，提供取消和打开设置选项
    /// 重构检查重点：国际化支持，用户体验优化，警告框的统一管理
    func ko_showNetworkAlert() {
        let alert = UIAlertController(title: "No Network Connection", message: "No network connection. Please check your internet settings.", preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "Cancel", style: .cancel))
        alert.addAction(UIAlertAction(title: "Open Settings", style: .default) { _ in
            if let settingsURL = URL(string: UIApplication.openSettingsURLString) {
                UIApplication.shared.open(settingsURL)
            }
        })
        present(alert, animated: true)
    }
    
    /// 检查网络可用性
    /// 功能：使用NWPathMonitor检查网络连接状态
    /// 重构检查重点：网络检查的实时性，资源清理，异步回调的线程安全性
    fileprivate func ko_isNetworkAvailable(completion: @escaping (Bool) -> Void) {
        let monitor = NWPathMonitor()
        let queue = DispatchQueue(label: "")
        
        monitor.pathUpdateHandler = { path in
            DispatchQueue.main.async {
                if path.status == .satisfied {
                    completion(true)
                } else {
                    completion(false)
                }
            }
            monitor.cancel()
        }
        
        monitor.start(queue: queue)
    }
}
