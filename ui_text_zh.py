from __future__ import annotations


MODEL_NAMES = {
    "caiman": "CaImAn 运动矫正/去抖动",
    "caiman_roi": "CaImAn 识别分割",
    "fast_roi": "快速 ROI 分割",
    "deepcad_rt": "DeepCAD-RT 深度学习降噪",
    "neuroseg3": "NeuroSeg3 自动 ROI 分割",
    "neuroalign": "NeuroAlign 脑图谱配准",
    "atlas_builder": "标准图谱构建",
}

ROI_STAT_COLUMN_LABELS = {
    "ROI": "ROI",
    "Mean": "均值",
    "Std": "标准差",
    "Max": "最大值",
    "Baseline_25pct": "基线第 25 百分位",
    "CV": "变异系数 CV",
    "Peak_Count": "峰值数量",
    "Trigger_Count": "触发数量",
}


PREPROCESS_PANEL_SPECS = {
    "caiman_motion": {
        "label": MODEL_NAMES["caiman"],
        "description": (
            "CaImAn 运动矫正/去抖动。分块刚性模式会先进行整体刚性矫正，再进行局部矫正；"
            "Patch 尺寸等于步长加重叠宽度。"
        ),
        "fields": [
            ("mode", "模式", "piecewise", (("rigid", "仅刚性"), ("piecewise", "分块刚性"))),
            ("max_shift", "最大整体位移 (px)", 12),
            ("stride", "Patch 步长 (px)", 48),
            ("overlap", "Patch 重叠 (px)", 24),
            ("max_deviation", "最大局部偏差 (px)", 5),
        ],
    },
    "builtin_rigid_motion": {
        "label": "快速运动矫正",
        "description": (
            "先执行原有两轮刚性配准，再按需校正局部形变；手动模式的参考起始帧从 0 开始计数。"
            "柔性强度为 0 时仅执行刚性矫正并保持原有结果，轻度局部运动建议使用 0.2-0.5；"
            "数值越大形变越强，也越可能改变细胞轮廓。局部块越小可跟踪越细的运动，但速度更慢、稳定性更低。"
            "最大局部形变是安全上限而非目标值；较强或复杂的形变建议使用 CaImAn 分块刚性。"
        ),
        "fields": [
            ("reference_mode", "参考帧模式", "auto", (("auto", "自动"), ("manual", "手动"))),
            ("reference_start", "参考起始帧", 0),
            ("reference_frames", "参考帧数量", 100),
            ("max_shift", "最大刚性位移 (px)", 15),
            ("flexible_strength", "柔性强度 (0=关闭)", 0.0),
            ("local_block_size", "局部块尺寸 (px)", 96),
            ("max_local_deformation", "最大局部形变 (px)", 3.0),
        ],
    },
    "auto_crop_edges": {
        "label": "自动裁剪无效边缘",
        "description": (
            "自动识别运动矫正后由填充、重复或空白像素形成的外缘线条。"
            "主预览中的蓝色框可整体拖动，也可拖动边线或控制点缩放；确认后仅裁剪当前临时视频、各通道和 ROI，"
            "不会修改原始导入文件。"
        ),
        "fields": [],
    },
    "image_shift": {
        "label": "图像行偏移校正",
        "description": "校正双光子隔行扫描产生的水平行偏移。",
        "fields": [
            ("range", "搜索范围 (+/- px)", 10),
            ("row_parity", "移动行", "odd", (("odd", "奇数行"), ("even", "偶数行"))),
        ],
    },
    "gaussian_smooth": {
        "label": "高斯平滑",
        "description": "逐帧进行空间高斯平滑。",
        "fields": [("sigma", "空间 sigma", 1.0)],
    },
    "median_filter": {
        "label": "中值滤波",
        "description": "逐帧进行空间中值滤波。",
        "fields": [("size", "核大小 (px)", 3)],
    },
    "temporal_bin_mean": {
        "label": "时间 Bin 均值",
        "description": (
            "沿时间轴对连续帧求均值，只压缩帧数，图像宽高与像素网格完全不变。"
            "输出帧数 = ⌈原帧数 ÷ Bin 帧数⌉，末尾不足一个 Bin 的残帧按实际帧数求均值。"
            "帧率、无效帧范围、基线窗口和刺激触发帧都会按 Bin 自动换算，"
            "只保留完全落在原区间内的 Bin，因此时间窗口对应的实际时长不变。"
            "Bin 越大信噪比越高，但快钙瞬变会被平均展宽；Bin 帧数至少为 2 且必须小于视频总帧数。"
        ),
        "fields": [("bin_frames", "Bin 帧数", 4)],
    },
    "frame_moving_average": {
        "label": "时间滑动平均",
        "description": (
            "沿时间轴对每一帧做中心滑动平均，帧数、帧率和图像尺寸都不变，只压低逐帧噪声。"
            "窗口为奇数时严格居中，偶数窗口在当前帧之后多取一帧；首尾按最近帧重复填充，不会产生偏暗的边缘帧。"
            "窗口越长越平滑，但快钙瞬变会被展宽；窗口若跨越无效帧标记，会把标记两侧的帧一并平均。"
        ),
        "fields": [("window", "滑动窗口 (帧)", 5)],
    },
    "background_subtract": {
        "label": "背景扣除",
        "description": "荧光背景抑制：用时间低分位估计弥散背景，再以空间平滑和可调强度扣除；不会把每帧直接做成黑底。",
        "fields": [
            ("background_percentile", "背景分位数 (%)", 20),
            ("sigma", "背景空间尺度 sigma", 20),
            ("subtraction_strength", "扣除强度 (0-1)", 1.0),
        ],
    },
    "bleach_correction": {
        "label": "光漂白校正",
        "description": "去除全画面的二次光漂白趋势。",
        "fields": [],
    },
    "enhance_contrast": {
        "label": "对比度增强",
        "description": "逐帧归一化后进行自适应直方图均衡。",
        "fields": [("clip_limit", "裁剪限制", 0.02)],
    },
    "display_adjustment": {
        "label": "显示调节",
        "description": (
            "仅调整预览和 AVI 导出的显示映射，不修改视频像素、ROI、dF/F 或后续预处理结果。"
            "阴影/高亮为显示百分位；亮度范围为 -100 至 100，对比范围为 0 至 300。"
        ),
        "fields": [
            ("shadows", "阴影 (%)", 1),
            ("highlights", "高亮 (%)", 99),
            ("brightness", "亮度 (-100 至 100)", 0),
            ("contrast", "对比 (0 至 300)", 100),
        ],
    },
    "detect_vessels": {
        "label": "检测血管/伪影",
        "description": "以红色蒙版预览可能的血管或伪影像素。",
        "fields": [("threshold", "阈值百分位", 90), ("alpha", "蒙版透明度", 0.45)],
    },
    "remove_vessel_artifact": {
        "label": "去除血管伪影",
        "description": "检测并抑制当前视频中的血管或伪影像素。",
        "fields": [("threshold", "阈值百分位", 90)],
    },
}


def preprocess_label(action_id: str) -> str:
    return PREPROCESS_PANEL_SPECS[action_id]["label"]
