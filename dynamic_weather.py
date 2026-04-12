import requests
import json


def fetch_hko_weather_risk():
    # 香港天文台 (HKO) 官方 Open Data API 接口
    warn_url = "https://data.weather.gov.hk/weatherAPI/opendata/weather.php?dataType=warnsum&lang=sc"
    weather_url = "https://data.weather.gov.hk/weatherAPI/opendata/weather.php?dataType=rhrread&lang=sc"

    print("📡 正在连接香港天文台 (HKO) 实时数据 API...")

    try:
        # 获取天气警告 (如台风、暴雨、雷暴)
        warn_response = requests.get(warn_url)
        warnings = warn_response.json()

        # 获取常规天气数据 (用于获取更新时间等)
        weather_response = requests.get(weather_url)
        weather_data = weather_response.json()

        # 提取数据更新时间，如果没有则用本地时间代替
        update_time = weather_data.get('updateTime', '刚刚')

        print("\n" + "=" * 45)
        print(f"🌦️ 实时天气与低空飞行风险评估 (更新时间: {update_time})")
        print("=" * 45)

        risk_score = 0
        risk_factors = []

        # 1. 检查并处理天气警告
        if warnings:
            print("⚠️ 当前生效的天气警告:")
            for key, details in warnings.items():
                warn_name = details.get('name', '未知警告')
                print(f"  🚨 {warn_name}")
                risk_factors.append(warn_name)

                # 根据警告类型增加风险分数 (这里是我们未来 Risk Model 的雏形)
                if "台风" in warn_name or "暴雨" in warn_name:
                    risk_score += 80  # 致命风险
                elif "雷暴" in warn_name or "强风" in warn_name:
                    risk_score += 50  # 高风险
                else:
                    risk_score += 20  # 中低风险警告
        else:
            print("✅ 当前无任何恶劣天气警告。")

        # 2. 评估全港 UTM 综合风险等级
        print("\n📊 综合飞行风险评估 (基于安全管理系统 SMS):")
        if risk_score == 0:
            print("🟢 风险等级: LOW (低风险)")
            print("   👉 建议: 所有静态禁飞区外，无人机/eVTOL 可正常运行。")
        elif risk_score < 60:
            print("🟡 风险等级: MODERATE (中风险)")
            print("   👉 建议: 飞行需谨慎，系统准备随时生成局部动态禁飞区。")
        else:
            print("🔴 风险等级: HIGH/CRITICAL (高/极高风险)")
            print("   👉 建议: 触发全城动态熔断机制！除紧急救援外，建议暂停低空飞行。")

        print("=" * 45)
        print("💡 下一步: 我们将把这个状态变成 UTM 系统的一个实时监控模块！")

    except Exception as e:
        print(f"❌ API 请求失败，请检查网络连接。错误信息: {e}")


if __name__ == "__main__":
    fetch_hko_weather_risk()