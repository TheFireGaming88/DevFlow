package io.github.thefiregaming88.devflow

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import org.json.JSONObject

/** The notifications: what the PC reports, and the permanent one of the connection. */
object Notices {
    const val PERMANENT_ID = 1
    private const val APPROVAL_ID = 2 // the tag is the approval
    private const val REPORT_ID = 3 // the tag is the kind and the conversation
    private const val APPROVALS = "approvals"
    private const val FINISHED = "finished"
    private const val ATTENTION = "attention"
    private const val CONNECTION = "connection"

    private class Kind(val title: Int, val channel: String)
    private val kinds = mapOf(
        "approval" to Kind(R.string.kind_approval, APPROVALS),
        "all_done" to Kind(R.string.kind_all_done, FINISHED),
        "failed" to Kind(R.string.kind_failed, ATTENTION),
        "question" to Kind(R.string.kind_question, ATTENTION),
    )

    private fun manager(context: Context) = context.getSystemService(NotificationManager::class.java)

    /** Creates the channels, or renames them after a change of language. */
    fun channels(texts: Context) {
        fun channel(id: String, name: Int, importance: Int, about: Int? = null) =
            NotificationChannel(id, texts.getString(name), importance).apply {
                about?.let { description = texts.getString(it) }
                if (id == CONNECTION) setShowBadge(false)
            }
        manager(texts).createNotificationChannels(
            listOf(
                channel(APPROVALS, R.string.channel_approvals, NotificationManager.IMPORTANCE_HIGH),
                channel(FINISHED, R.string.channel_finished, NotificationManager.IMPORTANCE_DEFAULT),
                channel(ATTENTION, R.string.channel_attention, NotificationManager.IMPORTANCE_DEFAULT),
                channel(CONNECTION, R.string.channel_connection, NotificationManager.IMPORTANCE_LOW, R.string.channel_connection_about),
            ),
        )
    }

    /**
     * Shows a `notify` message of the PC. An approval that was answered here is shown again
     * while its answer travels ([sending]) and when it did not arrive ([problem]).
     */
    fun show(context: Context, message: JSONObject, sending: Boolean = false, problem: Int? = null) {
        val name = message.optString("kind")
        val kind = kinds[name] ?: return
        if (!Hub.store.notifies(name)) return
        val texts = Hub.texts()
        val conversation = message.optString("conversation_id")
        val details = listOf(message.optString("title"), message.optString("text")).filter { it.isNotBlank() && it != "null" }
        val cut = name == "approval" && (message.optBoolean("cut") || Hub.isCut(message.optString("approval_id")))
        val remark = when {
            sending -> texts.getString(R.string.sending)
            problem != null -> texts.getString(problem)
            cut -> texts.getString(R.string.cut)
            else -> null
        }
        val builder = Notification.Builder(context, kind.channel)
            .setSmallIcon(R.drawable.ic_notice)
            .setColor(context.getColor(R.color.accent))
            .setContentTitle(texts.getString(kind.title))
            .setContentText(remark ?: details.joinToString(": "))
            .setStyle(Notification.BigTextStyle().bigText((listOfNotNull(remark) + details).joinToString("\n")))
            .setWhen(message.optLong("t", System.currentTimeMillis()))
            .setShowWhen(true)
            .setOnlyAlertOnce(problem == null)
            .setVisibility(Notification.VISIBILITY_PRIVATE)
            // What a locked screen shows instead: the kind, and nothing of the work.
            .setPublicVersion(
                Notification.Builder(context, kind.channel).setSmallIcon(R.drawable.ic_notice)
                    .setColor(context.getColor(R.color.accent)).setContentTitle(texts.getString(kind.title)).build(),
            )
            .setContentIntent(open(context, conversation))
        if (name != "approval") {
            manager(context).notify("$name:$conversation", REPORT_ID, builder.setAutoCancel(true).build())
            return
        }
        if (!sending) {
            builder.addAction(answer(context, message, approve = false, texts.getString(R.string.refuse)))
            if (!cut) builder.addAction(answer(context, message, approve = true, texts.getString(R.string.allow)))
        }
        manager(context).notify(message.optString("approval_id"), APPROVAL_ID, builder.build())
    }

    private fun answer(context: Context, message: JSONObject, approve: Boolean, label: String): Notification.Action {
        val intent = Intent(context, LinkService::class.java)
            .setAction(LinkService.DECIDE)
            // Extras do not tell pending intents apart, the address does.
            .setData(Uri.fromParts("devflow", message.optString("approval_id"), "$approve"))
            .putExtra("approve", approve)
            .putExtra("message", message.toString())
        val pending = PendingIntent.getForegroundService(context, 0, intent, PENDING)
        return Notification.Action.Builder(null, label, pending).apply {
            if (approve && Build.VERSION.SDK_INT >= 31) setAuthenticationRequired(true)
        }.build()
    }

    private fun open(context: Context, conversation: String?): PendingIntent {
        val intent = Intent(context, MainActivity::class.java)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            .setData(Uri.fromParts("devflow", conversation.orEmpty(), "open"))
            .putExtra("conversation", conversation)
        return PendingIntent.getActivity(context, 0, intent, PENDING)
    }

    fun remove(context: Context, approvalId: String) = manager(context).cancel(approvalId, APPROVAL_ID)

    /** Takes away the approvals that are no longer open. */
    fun keepApprovals(context: Context, open: Set<String>) = manager(context).activeNotifications
        .filter { it.id == APPROVAL_ID && it.tag !in open }.forEach { remove(context, it.tag) }

    /** The conversation is on screen: its reports have been seen. */
    fun seen(context: Context, conversation: String) = manager(context).activeNotifications
        .filter { it.id == REPORT_ID && it.tag.substringAfter(":") == conversation }
        .forEach { manager(context).cancel(it.tag, REPORT_ID) }

    fun removeAll(context: Context) = manager(context).activeNotifications
        .filter { it.id != PERMANENT_ID }.forEach { manager(context).cancel(it.tag, it.id) }

    fun revoked(context: Context) = manager(context).notify(
        "revoked", REPORT_ID,
        Notification.Builder(context, ATTENTION).setSmallIcon(R.drawable.ic_notice).setColor(context.getColor(R.color.accent))
            .setContentTitle(Hub.texts().getString(R.string.revoked)).setContentIntent(open(context, null)).setAutoCancel(true).build(),
    )

    /** The notification that Android asks for while the connection is kept. */
    fun permanent(context: Context): Notification {
        val texts = Hub.texts()
        val connected = Hub.connection != Link.State.OFFLINE && Hub.connection != Link.State.LIMITED
        val text = if (connected) texts.getString(R.string.listening, Hub.store.pairing?.host.orEmpty()) else texts.getString(R.string.no_connection)
        return Notification.Builder(context, CONNECTION).setSmallIcon(R.drawable.ic_notice).setColor(context.getColor(R.color.accent))
            .setContentTitle(text).setShowWhen(false).setOngoing(true).setContentIntent(open(context, null)).build()
    }

    private const val PENDING = PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT
}
