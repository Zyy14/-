export interface ApiResponse<T = unknown> {
  code: number;
  key?: string;
  msg: string;
  data: T;
  success: boolean;
  fail: boolean;
}

export interface CaptchaData {
  captcha: string;
  /** 文档字段名 verify，登录时作为 verifyKey */
  verify?: string;
  verifyKey?: string;
  /** 文档字段名 code，登录时作为 verifyCode */
  code?: string;
  verifyCode?: string;
}

export interface PaginatedRecords<T> {
  pageSize: number;
  totalCount: number;
  totalPages: number;
  currentPage: number;
  records: T[];
}

export interface PackageRecord {
  id: number;
  packageCode: string;
  packageName: string;
  nickname?: string;
  openCdn?: boolean;
  platform?: string;
  googleLoginKey?: string;
  translateType?: number;
  googleTranslateKey?: string;
  rongcloudKey?: string;
  agoraKey?: string;
  isTwoSide?: boolean;
  isCoverImage?: boolean;
  isOpenInvitation?: boolean;
  isCheck?: boolean;
  isEmailLogin?: boolean;
  bigoSdkUseRatio?: number;
  bigoPushStreamUseRatio?: number;
  sort?: number;
  createTime?: string;
  creator?: string;
  editTime?: string;
  editor?: string;
  apiEncryptKey?: string;
  isEncrypt?: boolean;
  isOpenImScript?: boolean;
  team?: string[];
  agentNames?: string[];
  showRoomFullScreen?: boolean;
  isVideoPkg?: boolean;
  isRandomRecommend?: boolean;
  rcAppKey?: string;
  rcAppSecret?: string;
  rcAreaCode?: string;
  rcNaviServer?: string;
  rcStatServer?: string;
  fbId?: string;
  fbIdClientToken?: string;
  attributionSdk?: string;
  secretKeyName?: string;
  domain?: string;
  encryptedSubDomain?: string;
  encryptedLogSubDomain?: string;
  attributionSdkPkgLatestVer?: string;
  pkgCategory?: string;
  appleLoginByDevice?: boolean;
  pkgStatus?: number;
  isWebApp?: boolean;
  naturalLimitSwitch?: boolean;
  appExtDataJson?: Record<string, string>;
  strategyExtDataJson?: Record<string, unknown>;
  isShowLiveTab?: boolean;
  minLiveUserLevel?: number;
  channelMode?: number;
  isVip?: boolean;
  businessType?: string;
  indiaRupeePriceStrategy?: string;
  privateRongcloudKey?: string;
  privateGoogleTranslateKey?: string;
  privateMicrosoftTranslateKey?: string;
  privateAgoraKey?: string;
  privateSharedSecret?: string;
  launchTeam?: string;
  overseaRonCloudKey?: string;
  overseaRonCloudKeySecret?: string;
  overseaServiceAddress?: string;
  appExtDataJsonValue?: Record<string, string>;
  [key: string]: unknown;
}

export interface StrategyRecord {
  id: string;
  strategyName: string;
  strategyContent?: unknown[];
  teams?: string[];
}

export type StepStatus = "pending" | "running" | "ok" | "warn" | "fail";

export interface WorkflowStep {
  id: string;
  name: string;
  status: StepStatus;
  message?: string;
}

export interface PackageWorkflowInput {
  newPkgCode: string;
  packageName: string;
  nickname: string;
  templatePkgCode?: string;
  skipCopy?: boolean;
  appDomain?: string;
  logDomain?: string;
  version?: string;
  fbId?: string;
  fbIdClientToken?: string;
  strategyNameContains?: string;
}

export interface GoodsWorkflowInput {
  newPkgCode: string;
  templateNormalGoodsRange: string;
  templateSubscriptionGoodsRange: string;
  targetNormalGoodsRange: string;
  targetSubscriptionGoodsRange: string;
}

export interface OperationsWorkflowInput {
  newPkgCode: string;
  defaultPromotionPrice?: number;
}

export interface GoodsRecord {
  goodsId?: string;
  code: string;
  name?: string;
  icon?: string;
  discount?: number;
  originalPrice?: number;
  price?: number;
  exchangeCoin?: number;
  isPromotion?: boolean;
  isForNew?: boolean;
  payChannel?: string;
  type?: number;
  parentCode?: string;
  subType?: number;
  thirdType?: string;
  validDays?: number;
  extraGainCoin?: number;
  originalPriceRupee?: number;
  priceRupee?: number;
  localPaymentPriceRupee?: number;
  exchangeDays?: number;
  originalExchangeCoin?: number;
  sortDesc?: number;
  isDisabled?: boolean;
  pkgNameList?: unknown[];
  teamList?: unknown[];
  authPkgNames?: string[];
  [key: string]: unknown;
}

export interface UserTacticsListRecord {
  id: number;
  userTacticsId: string;
  tacticsName?: string;
  isDefault?: boolean;
  pkgNames?: string[];
  rechargeGoodsCodes?: { code: string; originalPrice?: number }[];
  promotionGoodsCodes?: { code: string; originalPrice?: number }[];
  [key: string]: unknown;
}

export interface OneClickWorkflowInput {
  package: PackageWorkflowInput;
  goods: GoodsWorkflowInput;
  operations: OperationsWorkflowInput;
  runPackage?: boolean;
  runGoods?: boolean;
  runOperations?: boolean;
}

export interface PackageWorkflowCallbacks {
  onStep?: (step: WorkflowStep) => void;
}
