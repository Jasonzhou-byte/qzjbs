<template>
  <div class="settings-container">
    <el-card>
      <template #header>
        <div class="card-header">
          <span>全局配置</span>
          <div>
            <el-button @click="resetConfig" type="danger" plain>恢复默认</el-button>
            <el-button type="primary" @click="saveConfig" :loading="saving">保存配置</el-button>
          </div>
        </div>
      </template>

      <el-form :model="config" label-width="180px">
        <el-divider content-position="left">Oracle客户端</el-divider>
        
        <el-form-item label="Instant Client路径">
          <el-input v-model="config.oracle.instant_client_path" placeholder="/opt/oracle/instantclient" />
          <div class="form-tip">Oracle Instant Client 19c 库文件所在目录</div>
        </el-form-item>

        <el-divider content-position="left">数据库默认连接</el-divider>

        <el-form-item label="默认端口">
          <el-input-number v-model="config.oracle.default_port" :min="1" :max="65535" />
        </el-form-item>
        
        <el-form-item label="默认SID/服务名">
          <el-input v-model="config.oracle.default_sid" />
        </el-form-item>
        
        <el-form-item label="默认SYS密码">
          <el-input v-model="config.oracle.default_sys_password" type="password" show-password />
        </el-form-item>

        <el-divider content-position="left">文件路径 - Linux</el-divider>
        
        <el-form-item label="Dump文件目录">
          <el-input v-model="config.paths.dump_dir_linux" />
        </el-form-item>
        
        <el-form-item label="表空间文件目录">
          <el-input v-model="config.paths.tablespace_dir_linux" />
        </el-form-item>
        
        <el-form-item label="数据库备份目录">
          <el-input v-model="config.paths.backup_dir_linux" />
        </el-form-item>

        <el-divider content-position="left">表空间配置</el-divider>
        
        <el-form-item label="初始大小(MB)">
          <el-input-number v-model="config.tablespace.initial_size" :min="10" :max="5000" :step="10" />
          <div class="form-tip">每个数据文件的初始大小</div>
        </el-form-item>
        
        <el-form-item label="自动扩展大小(MB)">
          <el-input-number v-model="config.tablespace.next_size" :min="10" :max="1000" :step="10" />
          <div class="form-tip">空间不足时自动扩展的大小</div>
        </el-form-item>
        
        <el-form-item label="最大大小(GB)">
          <el-input-number v-model="config.tablespace.max_size" :min="1" :max="100" :step="1" />
          <div class="form-tip">单个数据文件的最大大小，Oracle 11g XE限制11GB</div>
        </el-form-item>
        
        <el-form-item label="数据文件数量">
          <el-input-number v-model="config.tablespace.file_count" :min="1" :max="10" :step="1" />
          <div class="form-tip">每个表空间的数据文件数量</div>
        </el-form-item>

        <el-divider content-position="left">Docker配置</el-divider>

        <el-form-item label="数据库运行在Docker">
          <el-switch v-model="config.docker.enabled" />
        </el-form-item>

        <template v-if="config.docker.enabled">
          <el-form-item label="容器名称">
            <el-input v-model="config.docker.container_name" placeholder="如 oracle11g" />
          </el-form-item>
          <el-form-item label="挂载源路径（宿主机）">
            <el-input v-model="config.docker.mount_source" placeholder="如 /home/a/oracle-data/dump" />
            <div class="form-tip">宿主机上的dump文件目录，会自动拷贝到容器内</div>
          </el-form-item>
          <el-form-item label="挂载目标路径（容器内）">
            <el-input v-model="config.docker.mount_target" placeholder="如 /home/a/oracle-data/dump" />
            <div class="form-tip">容器内的路径，Oracle DIRECTORY指向此路径</div>
          </el-form-item>
          <el-form-item>
            <el-button type="primary" @click="syncDumpFiles" :loading="syncing">
              同步dump文件到容器
            </el-button>
            <div class="form-tip">将宿主机dump目录的文件拷贝到容器内</div>
          </el-form-item>
        </template>

        <el-divider content-position="left">SSH远程执行配置</el-divider>

        <el-form-item label="启用SSH远程执行">
          <el-switch v-model="config.ssh.enabled" />
          <div class="form-tip">启用后，impdp等命令将通过SSH在远程服务器上执行</div>
        </el-form-item>

        <template v-if="config.ssh.enabled">
          <el-form-item label="SSH服务器地址">
            <el-input v-model="config.ssh.host" placeholder="如 192.168.16.130" />
          </el-form-item>
          <el-form-item label="SSH端口">
            <el-input-number v-model="config.ssh.port" :min="1" :max="65535" />
          </el-form-item>
          <el-form-item label="SSH用户名">
            <el-input v-model="config.ssh.username" placeholder="如 root" />
          </el-form-item>
          <el-form-item label="SSH密码">
            <el-input v-model="config.ssh.password" type="password" show-password />
          </el-form-item>
          <el-form-item label="SSH密钥文件（可选）">
            <el-input v-model="config.ssh.key_file" placeholder="如 /home/user/.ssh/id_rsa" />
            <div class="form-tip">如果使用密钥认证，填写密钥文件路径</div>
          </el-form-item>
        </template>

        <el-divider content-position="left">文件路径 - Windows</el-divider>
        
        <el-form-item label="Dump文件目录">
          <el-input v-model="config.paths.dump_dir_windows" />
        </el-form-item>
        
        <el-form-item label="表空间文件目录">
          <el-input v-model="config.paths.tablespace_dir_windows" />
        </el-form-item>
        
        <el-form-item label="数据库备份目录">
          <el-input v-model="config.paths.backup_dir_windows" />
        </el-form-item>

        <el-divider content-position="left">部署默认值</el-divider>
        
        <el-form-item label="默认版本">
          <el-select v-model="config.deploy.default_version">
            <el-option label="1.0" value="1.0" />
            <el-option label="2.0" value="2.0" />
            <el-option label="3.0" value="3.0" />
          </el-select>
        </el-form-item>
        
        <el-form-item label="默认操作系统">
          <el-radio-group v-model="config.deploy.default_os_type">
            <el-radio label="Linux">Linux</el-radio>
            <el-radio label="Windows">Windows</el-radio>
          </el-radio-group>
        </el-form-item>
      </el-form>
    </el-card>
  </div>
</template>

<script setup>
import { ref, onMounted, inject } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import axios from 'axios'

const saving = ref(false)
const syncing = ref(false)

// 使用全局配置
const globalConfig = inject('globalConfig')
const config = ref(globalConfig.value || {
  oracle: {
    instant_client_path: '',
    default_port: 1521,
    default_sid: '',
    default_sys_password: ''
  },
  paths: {
    dump_dir_linux: '',
    dump_dir_windows: '',
    tablespace_dir_linux: '',
    tablespace_dir_windows: '',
    backup_dir_linux: '',
    backup_dir_windows: ''
  },
  docker: {
    enabled: false,
    container_name: 'oracle11g',
    mount_source: '',
    mount_target: ''
  },
  ssh: {
    enabled: false,
    host: '',
    port: 22,
    username: 'root',
    password: '',
    key_file: ''
  },
  tablespace: {
    initial_size: 100,
    next_size: 50,
    max_size: 2,
    file_count: 2
  },
  deploy: {
    default_version: '3.0',
    default_os_type: 'Linux'
  }
})

// 配置已在App.vue中预加载，无需再获取

const saveConfig = async () => {
  saving.value = true
  try {
    await axios.put('/api/settings/', config.value)
    ElMessage.success('保存成功')
  } catch (e) {
    ElMessage.error('保存失败')
  } finally {
    saving.value = false
  }
}

const resetConfig = async () => {
  try {
    await ElMessageBox.confirm('确定恢复为默认配置？', '确认', { type: 'warning' })
    const res = await axios.post('/api/settings/reset')
    config.value = res.data
    ElMessage.success('已恢复默认配置')
  } catch (e) {
    if (e !== 'cancel') ElMessage.error('重置失败')
  }
}

const syncDumpFiles = async () => {
  syncing.value = true
  try {
    const res = await axios.post('/api/settings/sync-dump-files')
    if (res.data.success) {
      ElMessage.success(res.data.message)
    } else {
      ElMessage.error(res.data.message)
    }
  } catch (e) {
    ElMessage.error('同步失败: ' + (e.response?.data?.detail || e.message))
  } finally {
    syncing.value = false
  }
}

// 配置已在App.vue中预加载
</script>

<style scoped>
.settings-container {
  max-width: 900px;
  margin: 0 auto;
  padding: 20px;
}
.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.form-tip {
  font-size: 12px;
  color: #999;
  margin-top: 4px;
}
</style>
