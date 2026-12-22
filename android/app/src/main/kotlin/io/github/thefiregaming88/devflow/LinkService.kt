package io.github.thefiregaming88.devflow

import android.app.AlarmManager
import android.app.PendingIntent
import android.app.Service
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.net.ConnectivityManager
import android.net.Network
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.util.Log
import org.json.JSONObject

/** Keeps the connection open while the app is not on screen, and carries the buttons of the notifications. */
class LinkService : Service() {
    private val connectivity by lazy { getSystemService(ConnectivityManager::class.java) }
    private val network = object : ConnectivityManager.NetworkCallback() {
        private var current: Network? = null
        override fun onAvailable(network: Network) {
            if (current != null || Hub.connection != Link.State.CONNECTING) Hub.reconnect()
            current = network
        }
    }

    override fun onBind(intent: Intent?) = null

    override fun onCreate() {
        super.onCreate()
        running = true
        try {
            if (Build.VERSION.SDK_INT >= 34) {
                startForeground(Notices.PERMANENT_ID, Notices.permanent(this), ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE)
            } else {
                startForeground(Notices.PERMANENT_ID, Notices.permanent(this))
            }
        } catch (e: IllegalStateException) {
            // Android 12 and later refuse a start from the background without the battery exemption.
            Log.w("DevFlow", "the connection starts again when the app is opened", e)
            return stopSelf()
        }
        Hub.connect()
        connectivity.registerDefaultNetworkCallback(network, Handler(Looper.getMainLooper()))
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (Hub.store.pairing == null) {
            stopSelf()
            return START_NOT_STICKY
        }
        if (intent?.action == DECIDE) {
            Hub.decideFromNotification(JSONObject(intent.getStringExtra("message")!!), intent.getBooleanExtra("approve", false))
        }
        Hub.check()
        // A phone asleep does not notice a dead connection: this alarm looks every ten minutes.
        getSystemService(AlarmManager::class.java).setAndAllowWhileIdle(
            AlarmManager.ELAPSED_REALTIME_WAKEUP, SystemClock.elapsedRealtime() + 10 * 60 * 1000L, alarm(this),
        )
        return START_STICKY
    }

    override fun onDestroy() {
        running = false
        runCatching { connectivity.unregisterNetworkCallback(network) } // not registered after a refused start
        Hub.disconnect()
        super.onDestroy()
    }

    companion object {
        const val DECIDE = "decide"
        private var running = false

        fun start(context: Context) {
            if (Hub.store.pairing == null) return
            try {
                context.startForegroundService(Intent(context, LinkService::class.java))
            } catch (e: IllegalStateException) {
                Log.w("DevFlow", "the connection starts again when the app is opened", e)
            }
        }

        fun stop(context: Context) {
            context.getSystemService(AlarmManager::class.java).cancel(alarm(context))
            context.stopService(Intent(context, LinkService::class.java))
        }

        /** Brings the text of the permanent notification up to date. */
        fun showState(context: Context) {
            if (!running) return
            context.getSystemService(android.app.NotificationManager::class.java).notify(Notices.PERMANENT_ID, Notices.permanent(context))
        }

        private fun alarm(context: Context) = PendingIntent.getForegroundService(
            context, 0, Intent(context, LinkService::class.java).setAction("check"), PendingIntent.FLAG_IMMUTABLE,
        )
    }
}

/** After the phone starts and after an update of the app the connection comes back by itself. */
class RestartReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action in setOf(Intent.ACTION_BOOT_COMPLETED, Intent.ACTION_MY_PACKAGE_REPLACED)) LinkService.start(context)
    }
}
