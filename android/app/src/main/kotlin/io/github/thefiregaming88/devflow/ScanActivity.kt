package io.github.thefiregaming88.devflow

import android.Manifest
import android.app.Activity
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import android.view.View
import android.view.WindowInsets
import android.widget.TextView
import com.google.zxing.BarcodeFormat
import com.journeyapps.barcodescanner.DecoratedBarcodeView
import com.journeyapps.barcodescanner.DefaultDecoderFactory

/** Reads the QR code on the PC and gives its text back. */
class ScanActivity : Activity() {
    private lateinit var camera: DecoratedBarcodeView

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.scan)
        camera = findViewById(R.id.camera)
        camera.setStatusText("")
        camera.barcodeView.decoderFactory = DefaultDecoderFactory(listOf(BarcodeFormat.QR_CODE))
        val texts = Hub.texts()
        val hint = findViewById<TextView>(R.id.hint).apply { text = texts.getString(R.string.scan_hint) }
        findViewById<TextView>(R.id.close).apply {
            text = texts.getString(R.string.cancel)
            setOnClickListener { finish() }
        }
        findViewById<View>(R.id.bar).setOnApplyWindowInsetsListener { bar, insets ->
            if (Build.VERSION.SDK_INT >= 30) {
                val taken = insets.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.displayCutout())
                bar.setPadding(taken.left, taken.top, taken.right, taken.bottom)
            }
            insets
        }
        camera.decodeContinuous { result ->
            if (PairingCode.parse(result.text) != null) {
                camera.pause()
                setResult(RESULT_OK, Intent().putExtra("text", result.text))
                finish()
            } else {
                hint.text = texts.getString(R.string.scan_other)
            }
        }
        if (!allowed() && savedInstanceState == null) requestPermissions(arrayOf(Manifest.permission.CAMERA), 0)
    }

    private fun allowed() = checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, results: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, results)
        if (allowed()) return // onResume follows and starts the camera
        setResult(DENIED)
        finish()
    }

    override fun onResume() {
        super.onResume()
        if (allowed()) camera.resume()
    }

    override fun onPause() {
        camera.pause()
        super.onPause()
    }

    companion object {
        const val DENIED = RESULT_FIRST_USER
    }
}
