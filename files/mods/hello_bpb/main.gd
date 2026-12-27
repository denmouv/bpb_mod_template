extends Node
# 管理器把此节点挂在主场景下。只在运行时引用玩家本地的选项字体。

func _ready():
    var overlay = CanvasLayer.new()
    overlay.layer = 30
    add_child(overlay)

    var label = Label.new()
    label.name = "Greeting"
    label.text = "Hello, Backpack Battles!"
    label.align = Label.ALIGN_RIGHT
    label.valign = Label.VALIGN_CENTER
    label.mouse_filter = Control.MOUSE_FILTER_IGNORE
    label.add_font_override("font", preload("res://Interface/Options/OptionsFont.tres"))
    label.add_color_override("font_color", Color("#ffecd4"))
    overlay.add_child(label)
    label.anchor_left = 1.0
    label.anchor_right = 1.0
    label.margin_left = -600
    label.margin_right = -140
    label.margin_top = 40
    label.margin_bottom = 92

    # 信号直接连到临时图层，提前换场景时由引擎断开。
    get_tree().create_timer(3.0).connect("timeout", overlay, "queue_free")


func bpb_can_unload():
    # 全部节点只存在于此入口下面，无需修改游戏全局状态。
    return true


func bpb_unload():
    # 管理器负责释放入口，提前卸载时立即移除可见提示。
    for layer in get_children():
        layer.queue_free()
    return true
