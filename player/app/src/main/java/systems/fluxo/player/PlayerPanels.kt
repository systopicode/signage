package systems.fluxo.player

import android.content.Context
import android.content.res.ColorStateList
import android.graphics.Color
import android.graphics.Typeface
import android.os.Build
import android.text.InputFilter
import android.text.InputType
import android.text.SpannableString
import android.text.Spanned
import android.text.TextPaint
import android.text.method.LinkMovementMethod
import android.text.method.PasswordTransformationMethod
import android.text.style.ClickableSpan
import android.view.Gravity
import android.view.KeyEvent
import android.view.View
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.view.ViewGroup.LayoutParams.WRAP_CONTENT
import android.widget.ArrayAdapter
import android.widget.Button
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.Spinner
import android.widget.TextView
import kotlin.math.min
import kotlin.math.roundToInt

internal class PlayerPanels(private val context: Context, private val openWebsite: () -> Unit) {
    private val regular = context.resources.getFont(R.font.inter)
    private val bold = Typeface.create(regular, 700, false)
    private val petrol = context.getColor(R.color.fluxo_petrol)
    private val mango = context.getColor(R.color.fluxo_mango)
    private val ink = context.getColor(R.color.fluxo_ink)
    private val muted = context.getColor(R.color.fluxo_muted)
    private val light = context.getColor(R.color.fluxo_background)

    fun splash(exitDemo: (() -> Unit)? = null): View = FrameLayout(context).apply {
        addView(SplashLogo(context), FrameLayout.LayoutParams(MATCH_PARENT, MATCH_PARENT))
        if (exitDemo != null) {
            addView(actionButton(R.string.exit_demo, true, exitDemo),
                FrameLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT, Gravity.TOP or Gravity.CENTER_HORIZONTAL)
                    .apply { topMargin = dp(24) })
        }
    }

    private class SplashLogo(context: Context) : ImageView(context) {
        init {
            setBackgroundColor(context.getColor(R.color.fluxo_petrol))
            setImageResource(R.drawable.fluxo_logo)
            contentDescription = context.getString(R.string.state_loading)
            scaleType = ScaleType.FIT_CENTER
        }

        override fun onSizeChanged(w: Int, h: Int, oldw: Int, oldh: Int) {
            super.onSizeChanged(w, h, oldw, oldh)
            val inset = (w - PlayerBranding.logoWidth(w, h)).coerceAtLeast(0) / 2
            setPadding(inset, 0, inset, 0)
        }
    }

    fun notice(title: String, message: String?, content: LinearLayout.() -> Unit): View {
        val metrics = context.resources.displayMetrics
        val short = min(metrics.widthPixels, metrics.heightPixels) / metrics.density
        val panel = LinearLayout(context).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER
            setPadding(dp(20), dp(18), dp(20), dp(18))
            val logoWidth = dp((short * .28f).coerceIn(112f, 340f).roundToInt())
            addView(ImageView(context).apply {
                setImageResource(R.drawable.fluxo_logo)
                contentDescription = context.getString(R.string.app_name)
            }, LinearLayout.LayoutParams(logoWidth, logoWidth * 3 / 10).apply { bottomMargin = dp(20) })
            addView(text(title, (short * .05f).coerceIn(26f, 60f), true).apply {
                gravity = Gravity.CENTER
                setTextColor(Color.WHITE)
            })
            if (!message.isNullOrBlank()) addView(text(message, (short * .0225f).coerceIn(16f, 30f)).apply {
                gravity = Gravity.CENTER
                setTextColor(Color.rgb(224, 234, 239))
            }, spaced(12))
            content()
        }
        return ScrollView(context).apply {
            isFillViewport = true
            setBackgroundColor(petrol)
            addView(panel, FrameLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
        }
    }

    fun page(
        title: Int, message: String? = null, footerVersion: String? = null, messageColor: Int = R.color.fluxo_muted,
        linkWebsite: Boolean = true, content: LinearLayout.() -> Unit,
    ): View {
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
        message?.let { body(form, it).setTextColor(context.getColor(messageColor)) }
        form.content()
        if (footerVersion == null) return scroll

        return LinearLayout(context).apply {
            orientation = LinearLayout.VERTICAL
            addView(scroll, LinearLayout.LayoutParams(MATCH_PARENT, 0, 1f))
            val website = context.getString(R.string.website_name)
            val attribution = context.getString(R.string.legal_attribution, website, footerVersion)
            val linkStart = attribution.indexOf(website)
            val footer = text(attribution, 12f).apply {
                setBackgroundColor(petrol)
                setPadding(dp(16), dp(8), dp(16), dp(8))
                gravity = Gravity.CENTER
                minimumHeight = dp(44)
                setTextColor(light)
                setLinkTextColor(Color.WHITE)
                if (linkWebsite) text = SpannableString(attribution).apply {
                    setSpan(object : ClickableSpan() {
                        override fun onClick(widget: View) = openWebsite()

                        override fun updateDrawState(drawState: TextPaint) {
                            super.updateDrawState(drawState)
                            drawState.isUnderlineText = false
                        }
                    }, linkStart, linkStart + website.length, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
                }
                if (linkWebsite) movementMethod = LinkMovementMethod.getInstance()
                if (linkWebsite) setOnKeyListener { _, key, event ->
                    if (key != KeyEvent.KEYCODE_DPAD_CENTER && key != KeyEvent.KEYCODE_ENTER) return@setOnKeyListener false
                    if (event.action == KeyEvent.ACTION_UP) openWebsite()
                    true
                }
            }
            addView(footer, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
        }
    }

    fun body(container: LinearLayout, value: String): TextView = text(value, 16f).also {
        container.addView(it, spaced(10))
    }

    fun section(container: LinearLayout, label: Int) {
        container.addView(text(context.getString(label), 17f, emphasized = true), spaced(20))
    }

    fun field(container: LinearLayout, label: Int, hint: Int, type: Int, limit: Int? = null, prefix: String? = null): EditText {
        val input = EditText(context).apply {
            id = View.generateViewId()
            setSingleLine()
            inputType = type
            typeface = regular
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
        if (prefix == null) {
            container.addView(input, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
        } else {
            container.addView(LinearLayout(context).apply {
                gravity = Gravity.CENTER_VERTICAL
                addView(text(prefix, 16f))
                addView(input, LinearLayout.LayoutParams(0, WRAP_CONTENT, 1f))
            }, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
        }
        return input
    }

    fun disclosure(container: LinearLayout, label: Int, expanded: Boolean = false, content: LinearLayout) {
        fun update(button: Button, open: Boolean) {
            content.visibility = if (open) View.VISIBLE else View.GONE
            button.text = context.getString(label) + if (open) "  ▾" else "  ▸"
            button.contentDescription = context.getString(label)
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                button.stateDescription = context.getString(if (open) R.string.expanded else R.string.collapsed)
            }
        }
        val button = actionButton(label, primary = false) {}
        button.setOnClickListener { update(button, content.visibility != View.VISIBLE) }
        update(button, expanded)
        container.addView(button, spaced(8))
        container.addView(content, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
    }

    fun select(container: LinearLayout, label: Int, options: List<String>, selected: Int): Spinner {
        val spinner = Spinner(context).apply {
            id = View.generateViewId()
            minimumHeight = dp(48)
            adapter = ArrayAdapter(context, android.R.layout.simple_spinner_item, options).apply {
                setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item)
            }
            setSelection(selected)
        }
        container.addView(text(context.getString(label), 14f, emphasized = true).apply { labelFor = spinner.id }, spaced(12))
        container.addView(spinner, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
        return spinner
    }

    fun button(container: LinearLayout, label: Int, primary: Boolean = false, action: () -> Unit): Button {
        return actionButton(label, primary, action).also { container.addView(it, spaced(8)) }
    }

    fun actionButton(label: Int, primary: Boolean, action: () -> Unit): Button = Button(context).apply {
        setText(label)
        isAllCaps = false
        typeface = bold
        minHeight = dp(48)
        setTextColor(if (primary) ink else petrol)
        backgroundTintList = ColorStateList(
            arrayOf(intArrayOf(android.R.attr.state_focused), intArrayOf()),
            intArrayOf(if (primary) Color.rgb(255, 213, 106) else Color.rgb(255, 220, 136),
                if (primary) mango else Color.WHITE),
        )
        setOnClickListener { action() }
    }

    fun text(value: String, size: Float, emphasized: Boolean = false): TextView = TextView(context).apply {
        text = value
        textSize = size
        setTextColor(if (emphasized) ink else muted)
        typeface = if (emphasized) bold else regular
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
