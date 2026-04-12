import geopandas as gpd
import folium
import os


def analyze_esua_data(file_path):
    print(f"🚀 正在加载 eSUA 官方禁飞区数据: {file_path}")

    # 1. 读取 GeoJSON 文件
    try:
        # 修改点 1：这里直接使用传入的 file_path 变量
        gdf = gpd.read_file(file_path)
    except Exception as e:
        print(f"❌ 读取失败，请检查文件路径。错误: {e}")
        return

    # 2. 数据全貌体检 (Data Profiling)
    print("\n" + "=" * 40)
    print("📊 数据体检报告")
    print("=" * 40)
    print(f"总共包含禁飞区数量: {len(gdf)} 个")
    print(f"当前坐标系 (CRS): {gdf.crs}")
    print(f"数据包含的属性字段 (Columns): \n{list(gdf.columns)}")

    # 打印前 3 行数据看看长什么样（排除 geometry 几何列以方便阅读）
    cols_to_show = [col for col in gdf.columns if col != 'geometry']
    print("\n前 3 条数据属性预览:")
    print(gdf[cols_to_show].head(3))
    print("=" * 40)

    # 3. 生成本地交互式地图 (Folium)
    print("\n🗺️ 正在生成交互式底图...")

    # 增加一个防御性设计：确保不管数据有几个字段，都不会因为字段太少而报错
    display_cols = cols_to_show[:3] if len(cols_to_show) >= 3 else cols_to_show

    # 以香港中心点为基准初始化地图 (纬度 22.3, 经度 114.15)
    m = folium.Map(location=[22.3, 114.15], zoom_start=11, tiles="CartoDB positron")

    # 将 GeoJSON 数据添加到地图上
    folium.GeoJson(
        gdf,
        name="eSUA No-Fly Zones",
        style_function=lambda feature: {
            'fillColor': '#ff0000',  # 禁飞区用红色填充
            'color': '#8b0000',  # 边框深红色
            'weight': 1.5,
            'fillOpacity': 0.4,
        },
        # 鼠标点击多边形时弹出的信息框
        tooltip=folium.GeoJsonTooltip(
            fields=display_cols,
            aliases=[f"{col}:" for col in display_cols],
            localize=True
        )
    ).add_to(m)

    # 保存为 HTML 文件
    output_html = "HK_eSUA_BaseMap.html"
    m.save(output_html)
    print(f"✅ 地图已生成！请在浏览器中打开此文件查看: {os.path.abspath(output_html)}")


if __name__ == "__main__":
    # ==========================================
    # 修改点 2：将你的实际路径用双引号包起来
    # ==========================================
    FILE_PATH = "/Users/albert/Desktop/毕业设计/data/map.geojson"
    analyze_esua_data(FILE_PATH)