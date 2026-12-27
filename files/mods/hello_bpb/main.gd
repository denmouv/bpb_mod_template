extends Node
# 管理器把此节点挂在主场景下。示例仅使用 Godot 3.6 的公开接口。
# 在主场景右上方显示三秒，随后释放提示及计时器，不修改存档。

func _ready():
    var overlay = CanvasLayer.new()
    overlay.layer = 30
    add_child(overlay)

    var toast = PanelContainer.new()
    overlay.add_child(toast)
    toast.anchor_left = 1.0
    toast.anchor_right = 1.0
    toast.margin_left = -304
    toast.margin_right = -24
    toast.margin_top = 24
    toast.margin_bottom = 80
    toast.mouse_filter = Control.MOUSE_FILTER_IGNORE

    var style = StyleBoxFlat.new()
    style.bg_color = Color("#38251e")
    style.border_color = Color("#dda75c")
    style.set_border_width_all(2)
    style.set_corner_radius_all(8)
    toast.add_stylebox_override("panel", style)

    var label = Label.new()
    label.text = "Hello, Backpack Battles!"
    label.align = Label.ALIGN_CENTER
    label.add_color_override("font_color", Color("#fff0ca"))
    label.mouse_filter = Control.MOUSE_FILTER_IGNORE
    toast.add_child(label)

    # 使用节点连接，主场景提前退出时连接由引擎自动断开。
    get_tree().create_timer(3.0).connect("timeout", overlay, "queue_free")
