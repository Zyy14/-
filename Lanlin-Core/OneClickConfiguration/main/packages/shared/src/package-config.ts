import type { AppConfig } from "./config.js";
import { FALLBACK_PACKAGE } from "./config-defaults.js";
import { parseDomain } from "./domain.js";
import type { PackageRecord } from "./types.js";

export interface PackageDomainInput {
  appDomain: string;
  logDomain: string;
  version: string;
  fbId?: string;
  fbIdClientToken?: string;
  /** 由 getMarketTeam 等解析得到；优先于 config.overrides.agentNames */
  agentNames?: string[];
}

function defaultMissingFields(appExtDataShowInvite: string): Partial<PackageRecord> {
  return {
    privateRongcloudKey: "",
    privateGoogleTranslateKey: "",
    privateMicrosoftTranslateKey: "",
    privateAgoraKey: "",
    privateSharedSecret: "",
    overseaRonCloudKey: "",
    overseaRonCloudKeySecret: "",
    overseaServiceAddress: "",
    appExtDataJsonValue: { showInvite_1_0_0: appExtDataShowInvite },
  };
}

export function mergePackageConfigForChange(
  record: PackageRecord,
  config: AppConfig,
  domainInput: PackageDomainInput
): PackageRecord {
  const overrides = config.package.overrides;
  const merged: PackageRecord = {
    ...defaultMissingFields(FALLBACK_PACKAGE.appExtDataShowInvite),
    ...record,
  };

  const app = parseDomain(domainInput.appDomain);
  const log = parseDomain(domainInput.logDomain);
  merged.domain = app.topLevelDomain;
  merged.encryptedSubDomain = app.subDomain;
  merged.encryptedLogSubDomain = log.subDomain;
  merged.attributionSdkPkgLatestVer = domainInput.version.trim();
  if (domainInput.fbId !== undefined) merged.fbId = domainInput.fbId;
  else if (overrides?.fbId !== undefined) merged.fbId = overrides.fbId;
  if (domainInput.fbIdClientToken !== undefined) {
    merged.fbIdClientToken = domainInput.fbIdClientToken;
  } else if (overrides?.fbIdClientToken !== undefined) {
    merged.fbIdClientToken = overrides.fbIdClientToken;
  }

  if (domainInput.agentNames?.length) {
    merged.agentNames = [...domainInput.agentNames];
  } else if (overrides?.agentNames !== undefined) {
    merged.agentNames = overrides.agentNames;
  } else if (overrides?.launchTeam !== undefined) {
    merged.agentNames = [overrides.launchTeam];
  } else if (!merged.agentNames?.length) {
    merged.agentNames = [...FALLBACK_PACKAGE.agentNames];
  }
  if (overrides?.attributionSdk !== undefined) {
    merged.attributionSdk = overrides.attributionSdk;
  } else if (!merged.attributionSdk) {
    merged.attributionSdk = FALLBACK_PACKAGE.attributionSdk;
  }

  if (!merged.appExtDataJsonValue && merged.appExtDataJson) {
    merged.appExtDataJsonValue = { ...merged.appExtDataJson };
  }

  return merged;
}
