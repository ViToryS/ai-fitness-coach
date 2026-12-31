def fit_text_height(label, width):
    if width <= 0:
        return

    label.setMinimumHeight(0)
    label.setMinimumHeight(max(label.heightForWidth(width), 0))
