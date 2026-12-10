package com.shallwe.data.pay

import android.app.Activity
import android.content.Context
import com.android.billingclient.api.AcknowledgePurchaseParams
import com.android.billingclient.api.BillingClient
import com.android.billingclient.api.BillingClientStateListener
import com.android.billingclient.api.BillingFlowParams
import com.android.billingclient.api.BillingResult
import com.android.billingclient.api.ConsumeParams
import com.android.billingclient.api.PendingPurchasesParams
import com.android.billingclient.api.ProductDetails
import com.android.billingclient.api.Purchase
import com.android.billingclient.api.QueryProductDetailsParams
import com.android.billingclient.api.acknowledgePurchase
import com.android.billingclient.api.consumePurchase
import com.android.billingclient.api.queryProductDetails
import com.shallwe.domain.social.SwActionResult
import com.shallwe.net.SwNetState
import com.shallwe.net.SwShallWeRepository
import com.shallwe.net.ext.SwRechargeType
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlin.coroutines.resume

import dev.zacsweers.metro.AppScope
import dev.zacsweers.metro.Inject
import dev.zacsweers.metro.SingleIn

@SingleIn(AppScope::class)
@Inject
class SwBillingGateway(
    context: Context,
    private val swVarRepository: SwShallWeRepository,
) {
    private val swVarPurchases = Channel<Pair<Int, List<Purchase>?>>(Channel.UNLIMITED)
    private val swVarClient: BillingClient = BillingClient.newBuilder(context)
        .enablePendingPurchases(PendingPurchasesParams.newBuilder().enableOneTimeProducts().build())
        .setListener { result, purchases ->
            swVarPurchases.trySend(result.responseCode to purchases)
        }
        .build()

    suspend fun swFuncBuy(
        activity: Activity,
        productId: String,
        tplId: String,
        rechargeType: String,
        entry: String,
        scenario: String,
        accountId: String,
    ): SwActionResult {
        val order = swVarRepository.swFuncCreateOrder(
            payType = "GooglePay",
            swVarProductId = productId,
            swVarTplId = tplId,
            rechargeEntry = entry,
            channelId = "",
            adid = null,
            rechargeScenario = scenario,
        )
        val created = when (order) {
            is SwNetState.SwSuccess -> order.swVarData
            is SwNetState.SwFailure -> return SwActionResult.SwFailed(order.swVarError.message ?: "Order failed")
        }
        val bizId = created?.swVarBizId
        if (bizId.isNullOrEmpty()) return SwActionResult.SwFailed("Order id is empty")
        if (swFuncConnect() != BillingClient.BillingResponseCode.OK) {
            swVarRepository.swFuncPayFail(bizId, null, "billing disconnected")
            return SwActionResult.SwFailed("Billing unavailable")
        }
        val productType = if (rechargeType == SwRechargeType.VIP) {
            BillingClient.ProductType.SUBS
        } else {
            BillingClient.ProductType.INAPP
        }
        val details = swFuncQuery(productId, productType)
        if (details == null) {
            swVarRepository.swFuncPayFail(bizId, null, "product missing")
            return SwActionResult.SwFailed("Product unavailable")
        }
        val launched = if (productType == BillingClient.ProductType.SUBS) {
            swFuncLaunchSub(activity, accountId, details, created.swVarPurchaseToken)
        } else {
            swFuncLaunchInApp(activity, accountId, details)
        }
        if (launched != BillingClient.BillingResponseCode.OK) {
            return SwActionResult.SwFailed("Payment cancelled")
        }
        val purchase = swVarPurchases.receive().second?.firstOrNull()
        if (purchase == null || purchase.purchaseState != Purchase.PurchaseState.PURCHASED) {
            swVarRepository.swFuncPayFail(bizId, purchase?.orderId, "purchase not completed")
            return SwActionResult.SwFailed("Payment was not completed")
        }
        val verified = if (productType == BillingClient.ProductType.SUBS) {
            swVarRepository.swFuncSubGoogle(bizId, productId, purchase.orderId, purchase.purchaseToken)
        } else {
            swVarRepository.swFuncGooglePay(bizId, productId, purchase.orderId, purchase.purchaseToken)
        }
        return when (verified) {
            is SwNetState.SwSuccess -> {
                if (productType == BillingClient.ProductType.SUBS) {
                    if (!purchase.isAcknowledged) swFuncAcknowledge(purchase.purchaseToken)
                } else {
                    swFuncConsume(purchase.purchaseToken)
                }
                SwActionResult.SwOk
            }
            is SwNetState.SwFailure -> SwActionResult.SwFailed(verified.swVarError.message ?: "Verify failed")
        }
    }

    private suspend fun swFuncConnect(): Int {
        if (swVarClient.isReady) return BillingClient.BillingResponseCode.OK
        return suspendCancellableCoroutine { continuation ->
            swVarClient.startConnection(object : BillingClientStateListener {
                override fun onBillingServiceDisconnected() {
                    if (continuation.isActive) continuation.resume(BillingClient.BillingResponseCode.SERVICE_DISCONNECTED)
                }

                override fun onBillingSetupFinished(result: BillingResult) {
                    if (continuation.isActive) continuation.resume(result.responseCode)
                }
            })
        }
    }

    private suspend fun swFuncQuery(productId: String, productType: String): ProductDetails? {
        val params = QueryProductDetailsParams.newBuilder()
            .setProductList(
                listOf(
                    QueryProductDetailsParams.Product.newBuilder()
                        .setProductId(productId)
                        .setProductType(productType)
                        .build(),
                ),
            )
            .build()
        val result = swVarClient.queryProductDetails(params)
        return result.productDetailsList?.firstOrNull()
    }

    private fun swFuncLaunchInApp(activity: Activity, accountId: String, details: ProductDetails): Int {
        val params = BillingFlowParams.newBuilder()
            .setObfuscatedAccountId(accountId)
            .setProductDetailsParamsList(
                listOf(BillingFlowParams.ProductDetailsParams.newBuilder().setProductDetails(details).build()),
            )
            .build()
        return swVarClient.launchBillingFlow(activity, params).responseCode
    }

    private fun swFuncLaunchSub(activity: Activity, accountId: String, details: ProductDetails, oldToken: String?): Int {
        val offer = details.subscriptionOfferDetails?.firstOrNull()?.offerToken
        val product = BillingFlowParams.ProductDetailsParams.newBuilder()
            .setProductDetails(details)
            .apply { if (!offer.isNullOrEmpty()) setOfferToken(offer) }
            .build()
        val params = BillingFlowParams.newBuilder()
            .setObfuscatedAccountId(accountId)
            .setProductDetailsParamsList(listOf(product))
            .apply {
                if (!oldToken.isNullOrEmpty()) {
                    setSubscriptionUpdateParams(
                        BillingFlowParams.SubscriptionUpdateParams.newBuilder()
                            .setOldPurchaseToken(oldToken)
                            .setSubscriptionReplacementMode(
                                BillingFlowParams.SubscriptionUpdateParams.ReplacementMode.WITHOUT_PRORATION,
                            )
                            .build(),
                    )
                }
            }
            .build()
        return swVarClient.launchBillingFlow(activity, params).responseCode
    }

    private suspend fun swFuncConsume(token: String) {
        swVarClient.consumePurchase(ConsumeParams.newBuilder().setPurchaseToken(token).build())
    }

    private suspend fun swFuncAcknowledge(token: String) {
        swVarClient.acknowledgePurchase(AcknowledgePurchaseParams.newBuilder().setPurchaseToken(token).build())
    }
}
