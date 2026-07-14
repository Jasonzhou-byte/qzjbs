<template>
  <el-container class="app-container" v-loading="loading" element-loading-text="加载配置中...">
    <el-header>
      <div class="header-content">
        <h1>前置机自动化部署系统</h1>
        <el-menu :default-active="activeIndex" mode="horizontal" router class="header-menu">
          <el-menu-item index="/deploy">
            <el-icon><Setting /></el-icon><span>部署管理</span>
          </el-menu-item>
          <el-menu-item index="/history">
            <el-icon><Document /></el-icon><span>部署历史</span>
          </el-menu-item>
          <el-menu-item index="/environment">
            <el-icon><Monitor /></el-icon><span>环境检测</span>
          </el-menu-item>
          <el-menu-item index="/settings">
            <el-icon><Tools /></el-icon><span>全局配置</span>
          </el-menu-item>
        </el-menu>
      </div>
    </el-header>
    <el-main>
      <router-view v-if="!loading" />
    </el-main>
    <el-footer class="app-footer">
      <div class="footer-content">
        <span>开发人员：taofeng、zhaojichao、zhoudongdong</span>
        <span class="footer-divider">|</span>
        <span>版权归属：xining programme &copy;2026</span>
      </div>
    </el-footer>
  </el-container>
</template>

<script setup>
import { ref, computed, onMounted, provide } from 'vue'
import { useRoute } from 'vue-router'
import axios from 'axios'

const route = useRoute()
const activeIndex = computed(() => route.path)
const loading = ref(true)
const globalConfig = ref(null)

// 提供全局配置给子组件
provide('globalConfig', globalConfig)

// 预加载配置
onMounted(async () => {
  try {
    const res = await axios.get('/api/settings/')
    // 合并默认配置
    const defaultConfig = {
      oracle: { instant_client_path: '', default_port: 1521, default_sid: '', default_sys_password: '' },
      paths: { dump_dir_linux: '', dump_dir_windows: '', tablespace_dir_linux: '', tablespace_dir_windows: '', backup_dir_linux: '', backup_dir_windows: '' },
      docker: { enabled: false, container_name: 'oracle11g', mount_source: '', mount_target: '' },
      ssh: { enabled: false, host: '', port: 22, username: 'root', password: '', key_file: '' },
      tablespace: { initial_size: 100, next_size: 50, max_size: 2, file_count: 2 },
      deploy: { default_version: '3.0', default_os_type: 'Linux' }
    }
    globalConfig.value = {
      ...defaultConfig,
      ...res.data,
      oracle: { ...defaultConfig.oracle, ...(res.data.oracle || {}) },
      paths: { ...defaultConfig.paths, ...(res.data.paths || {}) },
      docker: { ...defaultConfig.docker, ...(res.data.docker || {}) },
      ssh: { ...defaultConfig.ssh, ...(res.data.ssh || {}) },
      tablespace: { ...defaultConfig.tablespace, ...(res.data.tablespace || {}) },
      deploy: { ...defaultConfig.deploy, ...(res.data.deploy || {}) }
    }
  } catch (e) {
    console.error('加载配置失败:', e)
  } finally {
    loading.value = false
  }
})
</script>

<style>
* { margin: 0; padding: 0; box-sizing: border-box; }
body { font-family: 'Helvetica Neue', Helvetica, 'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei', Arial, sans-serif; }
.app-container { min-height: 100vh; display: flex; flex-direction: column; }
.el-main { flex: 1; }
.el-header { background-color: #409eff; color: white; display: flex; align-items: center; padding: 0 20px; }
.header-content { width: 100%; display: flex; align-items: center; justify-content: space-between; }
.header-content h1 { font-size: 20px; font-weight: 500; }
.header-menu { background-color: transparent; border: none; }
.header-menu .el-menu-item { color: white !important; border-bottom: none !important; }
.header-menu .el-menu-item:hover { background-color: rgba(255,255,255,0.2) !important; }
.header-menu .el-menu-item.is-active { background-color: rgba(255,255,255,0.3) !important; }
.el-main { background-color: #f5f7fa; padding: 20px; }
.app-footer { background-color: #ffffff; border-top: 1px solid #ebeef5; height: auto !important; padding: 12px 20px; display: flex; align-items: center; justify-content: center; }
.footer-content { color: #909399; font-size: 13px; display: flex; align-items: center; gap: 8px; }
.footer-divider { color: #dcdfe6; }
</style>
