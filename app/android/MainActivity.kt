package io.github.woojunnoh.siriusnaut

import android.graphics.Color
import android.os.Bundle
import android.view.View
import android.webkit.JavascriptInterface
import android.webkit.WebView
import androidx.activity.enableEdgeToEdge
import androidx.core.graphics.ColorUtils
import androidx.core.view.ViewCompat
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat

/** 시계 줄과 아래 단추 줄, 자판에 화면이 가리지 않게 비켜 놓고, 비킨 자리를 화면의 색으로 칠한다 */
class MainActivity : TauriActivity() {
  private val all: View get() = findViewById(android.R.id.content)

  override fun onCreate(savedInstanceState: Bundle?) {
    enableEdgeToEdge()
    super.onCreate(savedInstanceState)
    ViewCompat.setOnApplyWindowInsetsListener(all) { v, insets ->
      val i = insets.getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout() or WindowInsetsCompat.Type.ime())
      v.setPadding(i.left, i.top, i.right, i.bottom)
      WindowInsetsCompat.CONSUMED
    }
    paint("#ffffff")
  }

  override fun onWebViewCreate(webView: WebView) {
    super.onWebViewCreate(webView)
    webView.addJavascriptInterface(Bars(), "Bars")
  }

  private fun paint(color: String) {
    val c = runCatching { Color.parseColor(color.trim()) }.getOrNull() ?: return
    all.setBackgroundColor(c)
    WindowCompat.getInsetsController(window, all).run {
      isAppearanceLightStatusBars = ColorUtils.calculateLuminance(c) > .5
      isAppearanceLightNavigationBars = isAppearanceLightStatusBars
    }
  }

  /** 화면이 부를 수 있는 것은 이 하나뿐이다(lib.rs의 BARS) */
  inner class Bars {
    @JavascriptInterface
    fun color(c: String) = runOnUiThread { paint(c) }
  }
}
