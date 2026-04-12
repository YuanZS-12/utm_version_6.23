import geopandas as gpd


def clean_and_standardize_data(input_file, output_file):
    print(f"🧹 开始清洗数据: {input_file}")

    # 1. 读取原始数据
    gdf = gpd.read_file(input_file)

    # 2. 我们只保留有用的业务字段，丢弃所有颜色、样式的垃圾字段
    # 假设 'name', 'type', 'description', 'geometry' 是我们需要的
    # 如果数据里没有 description，我们就用 get() 方法避免报错
    useful_columns = ['name', 'type', 'geometry']
    if 'description' in gdf.columns:
        useful_columns.insert(2, 'description')

    gdf_clean = gdf[useful_columns].copy()

    # 3. 重命名列名为标准英文 API 字段 (英文下划线命名法)
    rename_dict = {
        'name': 'zone_name',
        'type': 'zone_type',
        'description': 'remarks'
    }
    gdf_clean = gdf_clean.rename(columns=rename_dict)

    # 4. 强制加上一些我们后期风险模型 (Risk Model) 需要的基础字段
    # 给所有官方禁飞区打上最高风险标签和固定限高 (0米代表不可飞)
    gdf_clean['risk_level'] = 'CRITICAL'
    gdf_clean['max_altitude_m'] = 0

    # 5. 导出为纯净版的 GeoJSON
    # 统一转换为最标准的 WebGIS 2D 坐标系进行基础流转 (如果需要 3D 我们后续提取 Z 值)
    gdf_clean = gdf_clean.to_crs("EPSG:4326")
    gdf_clean.to_file(output_file, driver='GeoJSON')

    print("\n✅ 清洗完成！")
    print("✨ 清洗后的纯净字段如下:")
    print(gdf_clean.columns.tolist())
    print(f"📁 干净的数据已保存至: {output_file}")


if __name__ == "__main__":
    # 你的原始文件路径
    INPUT_PATH = "/Users/albert/Desktop/毕业设计/data/map.geojson"

    # 我们将生成一个全新的、纯净的文件，专门给你的后端 API 用
    OUTPUT_PATH = "/Users/albert/Desktop/毕业设计/data/UTM_Base_NoFly.geojson"

    clean_and_standardize_data(INPUT_PATH, OUTPUT_PATH)