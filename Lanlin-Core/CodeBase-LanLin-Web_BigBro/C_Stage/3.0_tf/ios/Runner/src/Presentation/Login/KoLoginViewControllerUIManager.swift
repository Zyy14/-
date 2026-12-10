//
//  KoLoginViewControllerUIManager.swift
//  Swift-Web
//
//  Created by Refactor on 2026/01/16.
//

import UIKit
import SnapKit

/// 登录界面UI管理辅助类
class KoLoginViewControllerUIManager {
    weak var viewController: KoLoginViewController?
    
    init(viewController: KoLoginViewController) {
        self.viewController = viewController
    }
    
    /// 设置UI
    func ko_setupUI() {
        guard let vc = viewController else { return }
        
        vc.view.backgroundColor = .white
        
        vc.view.addSubview(vc.ko_backgroundImageView)
        vc.ko_backgroundImageView.snp.makeConstraints { make in
            make.edges.equalToSuperview()
        }
        
        vc.view.addSubview(vc.ko_indicatorView)
        vc.ko_indicatorView.snp.makeConstraints { make in
            make.centerX.equalToSuperview()
            make.bottom.equalTo(vc.view.snp.bottom).offset(-80)
        }
        
        vc.view.addSubview(vc.ko_contentView)
        vc.ko_contentView.snp.makeConstraints { make in
            make.center.equalToSuperview()
            make.width.equalTo(335)
            make.height.equalTo(183)
        }
        
        vc.ko_contentView.addSubview(vc.ko_codeArea)
        vc.ko_codeArea.snp.makeConstraints { make in
            make.top.equalTo(vc.ko_contentView).offset(50)
            make.width.equalTo(300)
            make.height.equalTo(54)
            make.centerX.equalToSuperview()
        }
        
        vc.ko_codeArea.addSubview(vc.ko_codeTextField)
        vc.ko_codeArea.addSubview(vc.ko_startButton)
        vc.ko_codeTextField.snp.makeConstraints { make in
            make.top.bottom.equalToSuperview()
            make.left.equalToSuperview().offset(16)
            make.right.equalTo(vc.ko_startButton.snp.left).offset(-10)
        }
        vc.ko_startButton.snp.makeConstraints { make in
            make.centerY.equalToSuperview()
            make.right.equalToSuperview().offset(-10)
            make.height.equalTo(34)
            make.width.equalTo(vc.ko_startButton.bounds.size.width)
        }
        
        vc.ko_contentView.addSubview(vc.ko_switchOtherArea)
        vc.ko_switchOtherArea.snp.makeConstraints { make in
            make.top.equalTo(vc.ko_codeArea.snp.bottom).offset(25)
            make.centerX.equalToSuperview()
            make.width.lessThanOrEqualTo(vc.ko_codeArea)
        }
        
        vc.ko_switchOtherArea.addSubview(vc.ko_switchOtherText)
        vc.ko_switchOtherText.snp.makeConstraints { make in
            make.left.centerY.equalToSuperview()
        }
        
        vc.ko_switchOtherArea.addSubview(vc.ko_switchOtherIcon)
        vc.ko_switchOtherIcon.snp.makeConstraints { make in
            make.left.equalTo(vc.ko_switchOtherText.snp.right).offset(8)
            make.right.centerY.equalToSuperview()
            make.width.equalTo(24)
            make.height.equalTo(24)
        }
        
        vc.ko_contentView.addSubview(vc.ko_switchBackArea)
        vc.ko_switchBackArea.snp.makeConstraints { make in
            make.top.equalTo(vc.ko_codeArea)
            make.centerX.equalToSuperview()
            make.width.lessThanOrEqualTo(vc.ko_codeArea)
        }
        
        vc.ko_switchBackArea.addSubview(vc.ko_switchBackText)
        vc.ko_switchBackText.snp.makeConstraints { make in
            make.right.centerY.equalToSuperview()
        }
        
        vc.ko_switchBackArea.addSubview(vc.ko_switchBackIcon)
        vc.ko_switchBackIcon.snp.makeConstraints { make in
            make.right.equalTo(vc.ko_switchBackText.snp.left).offset(-8)
            make.left.centerY.equalToSuperview()
            make.width.equalTo(24)
            make.height.equalTo(24)
        }
        
        vc.ko_contentView.addSubview(vc.ko_welcomeLabel)
        vc.ko_welcomeLabel.snp.makeConstraints { make in
            make.top.equalTo(vc.ko_contentView).offset(50)
            make.centerX.equalToSuperview()
            make.width.lessThanOrEqualTo(vc.ko_codeArea)
        }
        
        vc.ko_contentView.addSubview(vc.ko_fastArea)
        vc.ko_fastArea.snp.makeConstraints { make in
            make.top.equalTo(vc.ko_welcomeLabel.snp.bottom).offset(25)
            make.centerX.size.equalTo(vc.ko_codeArea)
        }
        
        vc.ko_fastArea.addSubview(vc.ko_fastContentView)
        vc.ko_fastContentView.snp.makeConstraints { make in
            make.center.equalToSuperview()
            make.width.lessThanOrEqualTo(vc.ko_fastArea).offset(-20)
        }
        
        vc.ko_fastContentView.addSubview(vc.ko_fastIcon)
        vc.ko_fastIcon.snp.makeConstraints { make in
            make.left.centerY.equalToSuperview()
            make.width.equalTo(20)
            make.height.equalTo(20)
        }
        
        vc.ko_fastContentView.addSubview(vc.ko_fastLabel)
        vc.ko_fastLabel.snp.makeConstraints { make in
            make.left.equalTo(vc.ko_fastIcon.snp.right).offset(15)
            make.right.centerY.equalToSuperview()
        }
        
        vc.ko_startButton.addTarget(vc, action: #selector(KoLoginViewController.ko_handleStartTapped), for: .touchUpInside)
        vc.ko_switchOtherArea.addTarget(vc, action: #selector(KoLoginViewController.ko_handleNextTapped), for: .touchUpInside)
        vc.ko_fastArea.addTarget(vc, action: #selector(KoLoginViewController.ko_handleFastTapped), for: .touchUpInside)
        vc.ko_switchBackArea.addTarget(vc, action: #selector(KoLoginViewController.ko_handleBackTapped), for: .touchUpInside)
        
        vc.ko_contentView.isHidden = true
        vc.ko_codeArea.isHidden = true
        vc.ko_switchOtherArea.isHidden = true
        vc.ko_welcomeLabel.isHidden = true
    }
    
    /// 更新邀请码UI
    func ko_updateInviteUi() {
        guard let vc = viewController else { return }
        vc.ko_handleFirstEnter = true
        vc.ko_indicatorView.stopAnimating()
        
        let isReviewMode = ko_determineReviewMode()
        
        if isReviewMode {
            ko_applyReviewModeUI()
        } else {
            ko_applyNormalModeUI()
        }
        
        ko_schedulePostUIUpdate()
    }
    
    /// 确定是否为审核模式
    private func ko_determineReviewMode() -> Bool {
        guard let vc = viewController else { return false }
        let showInvite = KoApp.default.ko_showInvite
        let isNewUser = !vc.ko_showFastEntry
        return showInvite && isNewUser
    }
    
    /// 应用审核模式UI
    private func ko_applyReviewModeUI() {
        guard let vc = viewController else { return }
        let config: [UIView: Bool] = [
            vc.ko_contentView: false,
            vc.ko_codeArea: true,
            vc.ko_welcomeLabel: false,
            vc.ko_fastArea: false,
            vc.ko_switchOtherArea: true,
            vc.ko_switchBackArea: true
        ]
        config.forEach { view, hidden in
            view.isHidden = hidden
        }
    }
    
    /// 应用正常模式UI
    private func ko_applyNormalModeUI() {
        guard let vc = viewController else { return }
        let baseConfig: [UIView: Bool] = [
            vc.ko_contentView: false,
            vc.ko_codeArea: false,
            vc.ko_welcomeLabel: true,
            vc.ko_fastArea: true,
            vc.ko_switchBackArea: true
        ]
        baseConfig.forEach { view, hidden in
            view.isHidden = hidden
        }
        
        let forceShow = KoApp.default.ko_forceShowOtherMethod == true
        let hasHistory = vc.ko_showFastEntry
        let shouldShowOther = forceShow || hasHistory
        vc.ko_switchOtherArea.isHidden = !shouldShowOther
    }
    
    /// 调度UI更新后任务
    private func ko_schedulePostUIUpdate() {
        guard let vc = viewController else { return }
        let delay = 0.1
        DispatchQueue.main.asyncAfter(deadline: .now() + delay) {
            vc.ko_checkPasteboard()
            
            let hasNetwork = vc.ko_viewModel.ko_getCurrentNetworkStatus()
            if !hasNetwork {
                vc.ko_showNetworkAlert()
            }
        }
    }
}
