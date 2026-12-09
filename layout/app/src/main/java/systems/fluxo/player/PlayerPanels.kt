package systems.fluxo.player

import android.content.Context
import android.content.res.ColorStateList
import android.graphics.Color
import android.graphics.Typeface
import android.text.InputFilter
import android.text.InputType
import android.text.method.PasswordTransformationMethod
import android.view.Gravity
import android.view.View
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.view.ViewGroup.LayoutParams.WRAP_CONTENT
import android.widget.Button
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import kotlin.math.min
import kotlin.math.roundToInt

internal class PlayerPanels(private val context: Context) {
    private val petrol = context.getColor(R.color.fluxo_petrol)
    private val mango = context.getColor(R.color.fluxo_mango)
    private val ink = context.getColor(R.color.fluxo_ink)
    private val muted = context.getColor(R.color.fluxo_muted)
    private val light = context.getColor(R.color.fluxo_background)

    fun page(title: Int, message: String? = null, content: LinearLayout.() -> Unit): View {
        val scroll = ScrollView(context).apply {
            isFillViewport = true
            setBackgroundColor(light)
        }
        val page = LinearLayout(context).apply { orientation = LinearLayout.VERTICAL }
        scroll.addView(page, FrameLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))

        val header = FrameLayout(context).apply { setBackgroundColor(petrol) }
        page.addView(header, LinearLayout.LayoutParams(MATCH_PARENT, dp(104)))
        val logo = ImageView(context).apply {
            setImageResource(R.drawable.fluxo_logo)
            scaleType = ImageView.ScaleType.FIT_CENTER
            contentDescription = context.getString(R.string.app_name)
        }
        header.addView(logo, FrameLayout.LayoutParams(dp(192), dp(66), Gravity.CENTER))
        header.addView(View(context).apply { setBackgroundColor(mango) },
            FrameLayout.LayoutParams(dp(44), dp(3), Gravity.CENTER_HORIZONTAL or Gravity.BOTTOM))

        val form = object : LinearLayout(context) {
            override fun onMeasure(widthMeasureSpec: Int, heightMeasureSpec: Int) {
                val width = min(MeasureSpec.getSize(widthMeasureSpec), dp(560))
                super.onMeasure(MeasureSpec.makeMeasureSpec(width, MeasureSpec.EXACTLY), heightMeasureSpec)
            }
        }.apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(24), dp(24), dp(24), dp(24))
        }
        page.addView(form, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT).apply {
            gravity = Gravity.CENTER_HORIZONTAL
        })
        form.addView(text(context.getString(title), 25f, emphasized = true))
        message?.let { body(form, it) }
        form.content()
        return scroll
    }

    fun body(container: LinearLayout, value: String): TextView = text(value, 16f).also {
        container.addView(it, spaced(10))
    }

    fun section(container: LinearLayout, label: Int) {
        container.addView(text(context.getString(label), 17f, emphasized = true), spaced(20))
    }

    fun field(container: LinearLayout, label: Int, hint: Int, type: Int, limit: Int? = null): EditText {
        val input = EditText(context).apply {
            id = View.generateViewId()
            setSingleLine()
            inputType = type
            if (type == PIN_INPUT) transformationMethod = PasswordTransformationMethod.getInstance()
            setTextColor(ink)
            setHintTextColor(muted)
            setHint(hint)
            minHeight = dp(48)
            importantForAutofill = View.IMPORTANT_FOR_AUTOFILL_NO
            isSaveEnabled = false
            if (limit != null) filters = arrayOf(InputFilter.LengthFilter(limit))
        }
        val caption = text(context.getString(label), 14f, emphasized = true).apply { labelFor = input.id }
        container.addView(caption, spaced(15))
        container.addView(input, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
        return input
    }

    fun pinEntry(): EditText = EditText(context).apply {
        setHint(R.string.pin_hint)
        setSingleLine()
        inputType = PIN_INPUT
        transformationMethod = PasswordTransformationMethod.getInstance()
        filters = arrayOf(InputFilter.LengthFilter(10))
        importantForAutofill = View.IMPORTANT_FOR_AUTOFILL_NO
        isSaveEnabled = false
    }

    fun button(container: LinearLayout, label: Int, primary: Boolean = false, action: () -> Unit): Button {
        return Button(context).apply {
            setText(label)
            isAllCaps = false
            minHeight = dp(48)
            setTextColor(if (primary) ink else petrol)
            backgroundTintList = ColorStateList(
                arrayOf(intArrayOf(android.R.attr.state_focused), intArrayOf()),
                intArrayOf(if (primary) Color.rgb(255, 213, 106) else Color.rgb(255, 220, 136),
                    if (primary) mango else Color.WHITE),
            )
            setOnClickListener { action() }
            container.addView(this, spaced(8))
        }
    }

    fun text(value: String, size: Float, emphasized: Boolean = false): TextView = TextView(context).apply {
        text = value
        textSize = size
        setTextColor(if (emphasized) ink else muted)
        if (emphasized) typeface = Typeface.create("sans-serif-medium", Typeface.NORMAL)
        setLineSpacing(dp(2).toFloat(), 1f)
    }

    fun dp(value: Int): Int = (value * context.resources.displayMetrics.density).roundToInt()

    private fun spaced(top: Int) = LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT).apply {
        topMargin = dp(top)
    }

    companion object {
        const val PIN_INPUT = InputType.TYPE_CLASS_NUMBER or InputType.TYPE_NUMBER_VARIATION_PASSWORD
    }
}
