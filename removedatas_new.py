# -*- coding: utf-8 -*-
"""
保证内存多少G
"""
import os
import shutil
import datetime as dt
import glob
import logging
import configparser
import fnmatch
import time
import re

##覆冰期
icemonth = [1, 2, 3, 11, 12]

##读取config文件
config = configparser.ConfigParser()
# config.read("delconfig.ini")
try:
    config.read('delconfig.ini', encoding="utf-8")
except Exception:
    config.read('delconfig.ini', encoding="utf-8-sig")

path = config.get("Path", "rootdir")

# bakdata
bakDataPath = config.get("bakdata", "bakdata")
bakdatafilepathsList = config.get("bakdata", "bakdatafilepathsList")
# #需要检测的磁盘
disk = config.get("Data", "disk")

# save2Dirs = config.get("Dir", "save2Dirs").replace(' ','').split(',')
common_filepaths = config.get("CommonFile", "filepaths")
common_filepaths = common_filepaths.split(',')
middle_filepaths = config.get("MiddleFile", "middle_filepaths")
middle_filepaths = middle_filepaths.split(',')
highdata_paths = config.get("highdata", "highdata_paths")
highdata_paths = highdata_paths.split(',')
src_path = config.get("Arcing_src", "src_path")
common_thresh = config.getint('Thresh', 'common_thresh')
middle_thresh = config.getint('Thresh', 'middle_thresh')
highdata_thresh = config.getint('Thresh', 'highdata_thresh')  ## 高频原始数据保留天数
arcing_thresh = config.getint('Thresh', 'arcing_thresh')
# highdata_savethresh=config.getint('Thresh','highdata_savethresh')  ## 高频原始数据保留天数

## bakdata数据保留天数
bakData_thresh = config.getint('Thresh', 'bakData_thresh')

## lowdata数据保留天数
lowdata_thresh = config.getint('Thresh', 'lowdata_thresh')

accumfftpath = config.get("accumfft", "accumfft_path")
lowdatapath = config.get("lowdata", "lowdata_path")
lowdatapaths = lowdatapath.split(',')
freqbandpath = config.get("freqband", "freqband_path")
accumfft_path = config.get("accumfft", "accumfft_path")
## #磁盘容量阈值(检测到容量低于该值时启动数据删除程序）
th = config.getint("Data", "th")
# thresh=config.getint("Thresh", "ThreshDay")
linename = config.get("LineName", "Name")

def MakeDir(fpath):
    """
    创建目录
    """
    try:
        if os.path.exists(fpath):
            if not os.path.isdir(fpath):
                os.remove(fpath)
                os.makedirs(fpath)
        else:
            os.makedirs(fpath)
    except:
        return False
    return True

def GetLog(logtype):
    """
    创建日志实例
    """

    today = dt.date.today()
    if MakeDir(os.getcwd() + '/' + logtype):
        log_name = os.getcwd() + '/' + '%s/' % logtype + logtype + '_%s.log' % today.strftime("%Y%m%d")
    else:
        log_name = os.getcwd() + '/' + logtype + '_%s.log' % today.strftime("%Y%m%d")

    logger = logging.getLogger(logtype)
    logger.setLevel(level=logging.INFO)
    handler = logging.FileHandler(log_name)
    handler.setLevel(logging.INFO)
    formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    handler.setFormatter(formatter)
    logger.handlers.clear()
    logger.addHandler(handler)

    return logger

# def get_fs_info():
#     """
#     获取文件系统信息
#     包含分区的大小、已用量、可用量、使用率、挂载点信息
#     """
#     tmplist = []
#     c = wmi.WMI()
#     # print(c)
#     # 获取硬盘分区
#     for physical_disk in c.Win32_DiskDrive():
#         for partition in physical_disk.associators("Win32_DiskDriveToDiskPartition"):
#             for logical_disk in partition.associators("Win32_LogicalDiskToPartition"):
#                 if (logical_disk.Caption == disk):
#                     tmpdict = {}
#                     tmpdict["Caption"] = logical_disk.Caption
#                     tmpdict["DiskTotal"] = int(
#                         logical_disk.Size) / 1024 / 1024 / 1024  # 将字符串size转为数字；磁盘中空间最小单位为‘B’1G=1024MB=1024*1024KB=1024^3B
#                     tmpdict["UseSpace"] = (int(logical_disk.Size) - int(logical_disk.FreeSpace)) / 1024 / 1024 / 1024
#                     tmpdict["FreeSpace"] = int(logical_disk.FreeSpace) / 1024 / 1024 / 1024
#                     tmpdict["Percent"] = int(
#                         100.0 * (int(logical_disk.Size) - int(logical_disk.FreeSpace)) / int(logical_disk.Size))
#                     tmpdict['tf'] = (tmpdict["FreeSpace"] < th)
#                     tmplist.append(tmpdict)
#
#                 else:
#                     pass
#     return tmplist
def get_fs_info():
    """
    获取文件系统信息 - Linux 精准锁定版
    """
    tmplist = []
    try:
        # 这里的 disk 变量就是你的 "/mnt/kpdata"
        st = os.statvfs(disk)

        total = (st.f_blocks * st.f_frsize) / (1024 ** 3)
        free = (st.f_bavail * st.f_frsize) / (1024 ** 3)
        used = total - free
        percent = int(100.0 * used / total)

        tmpdict = {}
        tmpdict["Caption"] = disk
        tmpdict["DiskTotal"] = total
        tmpdict["UseSpace"] = used
        tmpdict["FreeSpace"] = free
        tmpdict["Percent"] = percent
        # 核心：只有配置的那个大盘不够了，tf 才为 True
        tmpdict['tf'] = (free < th)
        tmplist.append(tmpdict)
    except Exception as e:
        # 防止路径不存在时程序崩溃，并记录错误
        print(f"读取磁盘信息失败: {e}")
        tmplist.append({"Caption": disk, "FreeSpace": 9999, "tf": False})

    return tmplist

def WalkFiles(filepath, pattern='*.*'):
    pathlists = []
    filenames = []
    for root, dirs, files in os.walk(filepath):
        for file in files:
            if fnmatch.fnmatch(file, pattern):
                pathlists.append(root + '/' + file)
                filenames.append(file)
    return pathlists, filenames

def parse_filetime(filename, ftype):
    """
    从文件名中提取时间，不依赖固定下标切片：
    兼容 YYYYMMDD 与 YYYYMMDD-HHMMSS，避免业务改名后整批文件解析失败
    """
    if ftype == '*.bin':
        m = re.search(r'(\d{8}-\d{6})', filename)
        if m:
            return dt.datetime.strptime(m.group(1), '%Y%m%d-%H%M%S')
        m = re.search(r'(\d{8})', filename)
        if m:
            return dt.datetime.strptime(m.group(1), '%Y%m%d')
        raise ValueError('文件名中未找到 YYYYMMDD 日期')

    if ftype == '*.dat':
        # 优先匹配完整 YYYYMMDD，避免历史固定切片误取到时分秒数字
        m = re.search(r'(\d{8})(?:[-_.]|$)', filename)
        if m:
            return dt.datetime.strptime(m.group(1), '%Y%m%d')
        # 兼容历史命名：固定切片位置的 6 位 YYMMDD
        try:
            return dt.datetime.strptime('20' + filename[-21:-15], '%Y%m%d')
        except ValueError:
            pass
        m = re.search(r'(\d{6})(?:[-_.]|$)', filename)
        if m:
            return dt.datetime.strptime('20' + m.group(1), '%Y%m%d')
        raise ValueError('文件名中未找到日期字段')

    raise ValueError('不支持的文件类型：%s' % ftype)


def filestime(filedir, ftype, logger1, logger):
    """
    获取所有bin或dat文件的文件名中的时间
        :param filedir: accumfft或freqband,lowdata,sig路径
    :return: 时间[list]datetime
    """
    pathlists, filenames = WalkFiles(filedir, ftype)

    filestime_list = []
    for idx in range(len(pathlists)):
        try:
            filedate = parse_filetime(filenames[idx], ftype)
            filestime_list.append(filedate)
        except Exception as e:
            # 记录具体文件名，便于定位命名规则变化
            logger1.error("%s文件时间读取出错：%s，文件名：%s" % (ftype, e, filenames[idx]))
            logger.error("%s文件时间读取出错：%s，文件名：%s" % (ftype, e, filenames[idx]))

    return filestime_list


def save_threshdays_datas(thresh, filedir, ftype):
    filetimes = filestime(filedir, ftype, logger1, logger)
    # print(filetimes)
    if len(filetimes) > 0:
        maxday = max(filetimes)
        minday = min(filetimes)
        threshday = maxday - dt.timedelta(days=thresh)  # 需要保留数据的最小时间
        return minday, threshday
    else:
        # 没有匹配文件或文件时间解析全部失败，返回 None 让调用方跳过删除
        return None, None

def warning():
    """
    当无数据可删的时候，发邮件预警
    :return:
    """

def del_all_dir_file(path, classDir, ftype, thresh):
    """
    删除预留天数以外的所有文件
    :param path:
    :param classDir:
    :param ftype:
    :return:
    """
    paths = path.split(',')
    for path in paths:
        path1 = path + '/' + classDir + '/'
        # pathlists, filenames = WalkFiles(path1, "*.bin")
        # if len(pathlists) == 0:
        #     print("%s此路径下没有目标文件" %(path1))
        #     continue
        filedir = path1
        # ftype = '*.bin'
        minday, threshday = save_threshdays_datas(thresh, filedir, ftype)
        print(minday, threshday)
        if minday is None or threshday is None:
            # 无匹配文件或文件名时间全部解析失败：只跳过当前路径，继续处理后续 path
            print("%s 路径下无匹配文件或文件时间解析失败，跳过删除" % path1)
            logger.info("%s 路径下无匹配文件或文件时间解析失败，跳过删除" % path1)
            continue
        if minday > threshday:
            print("%s 不存在 %d 天前数据，无需删除" % (classDir, thresh))
            continue
        # delDateDirTotal(path1, threshday)
        threshdayYear = threshday.year
        threshdayMonth = threshday.month

        print('开始删除保留前的文件夹')
        if not os.path.isdir(path1):
            continue
        dirList = os.listdir(path1)
        for dir in dirList:
            try:
                dir_path = os.path.join(path1, dir)
                if not os.path.isdir(dir_path):
                    continue
                if dir.isdigit() and int(dir) < threshdayYear:
                    shutil.rmtree(dir_path)
                    print('开始删除保留前的文件夹:{}'.format(dir_path))
                    logger.info('%s数据已删除' % dir_path)
                else:
                    dirList2 = os.listdir(dir_path)
                    for dir2 in dirList2:
                        try:
                            dir2_path = os.path.join(dir_path, dir2)
                            if dir2.isdigit() and int(dir2) < threshdayMonth:
                                shutil.rmtree(dir2_path)
                                print('开始删除保留前的文件夹:{}'.format(dir2_path))
                                logger.info('%s数据已删除' % dir2_path)
                        except:
                            pass
            except:
                pass
        if (tmplist[0]['tf']):
            for root, dirs, files in os.walk(path1):
                for file in files:
                    if fnmatch.fnmatch(file, ftype):
                        filePath = root + '/' + file
                        try:
                            # 与 save_threshdays_datas 使用同一套解析规则，保证分界线与单文件判定一致
                            filetime = parse_filetime(file, ftype)
                            if filetime < threshday:
                                os.remove(filePath)
                                print(file)
                                logger.info('删除%s下%s' % (classDir, file))
                        except Exception as e:
                            logger.error('解析/删除单个文件[%s]出错：%s' % (file, e))
                            logger1.error('解析/删除单个文件[%s]出错：%s' % (file, e))
            #
            # for file,filename in zip(pathlists,filenames):
            #     try:
            #         # keyWord = re.findall('_(.*?)-', file)[0]
            #         # keyWord = re.findall('_(.*?)$', keyWord)[0]
            #         keyWord = re.findall('_(\d{8})-', file)[0]
            #         filetime = dt.datetime.strptime(keyWord, '%Y%m%d')
            #         if filetime < threshday:
            #             os.remove(file)
            #             print(file)
            #             logger.info('删除%s下%s' % (classDir, filename))
            #     except  Exception as e:
            #         logger.error('删除数据出错：%s' % e)
            #         logger1.error('删除数据出错：%s' % e)
            # # 删除空目录
            for root, dirs, files in os.walk(path1, topdown=False):
                if root != path1 and not os.listdir(root):
                    try:
                        os.rmdir(root)
                    except Exception:
                        pass


def del_common_data_New(path, filepathsList, thresh, ftype):
    ### 只保留近几天的数据

    for classDir in filepathsList:
        try:
            tmplist = get_fs_info()  # 调用查看内存函数
            if (tmplist[0]['tf']):
                print("开始删除%s数据,只保留最近%d天数据" % (classDir, thresh))
                logger.info("开始删除%s数据,只保留最近%d天数据" % (classDir, thresh))
                # del_all_dir_file(path=path, classDir=classDir, ftype='*.bin', thresh = thresh)
                del_all_dir_file(path=path, classDir=classDir, ftype=ftype, thresh=thresh)
                logger.info('%s数据已删除' % classDir)
            else:
                print("空间已经够用，无需继续删除")
                logger.info('空间已经够用，无需继续删除')
        except Exception as e:
            logger.error('删除数据出错：%s' % e)
            logger1.error('删除数据出错：%s' % e)

    fghk = 0


def delorder(path, logger, lowpath, accumfft_path):
    """
    按顺序删除文件，先开始删除Naturalfre下除了lowdata和freqs以外文件夹
    再判断sig等文件日期是否与lowdata中的一致，
    再从lowdata数据开始按序删除，
    :param path: results路径
    :param tmplist: 内存是否不够
    :return:
    """

    ftype = '*.bin'

    ###删除发回文件，第一条线路删除完毕后删除第二条线路
    del_common_data_New(path, common_filepaths, common_thresh, ftype)

    ### 删除中间结果数据
    del_common_data_New(path, middle_filepaths, middle_thresh, ftype)

    ### 删除高频原始数据
    del_common_data_New(path, highdata_paths, highdata_thresh, ftype)


logtype = '%s_del_info' % linename
logger = GetLog(logtype)
logtype1 = '%s_del_error' % linename
logger1 = GetLog(logtype1)

tmplist = get_fs_info()
print(tmplist)

lowpath = path + '/' + lowdatapath + '/'
accumfft_path = path + '/' + accumfftpath + '/'

if os.path.exists(disk):
    logger1.info('starting.......')
    logger.info('starting.......')

    tmplist = get_fs_info()  # 调用函数
    logger.info('删除程序运行前，%s盘剩余空间为：%.4fGB' % (tmplist[0]['Caption'], tmplist[0]['FreeSpace']))
    if (tmplist[0]['tf']):
        logger.info('磁盘内存不足，%s盘剩余空间为：%.4fGB，开始删除' % (tmplist[0]['Caption'], tmplist[0]['FreeSpace']))
        logger1.info('磁盘内存不足，%s盘剩余空间为：%.4fGB，开始删除' % (tmplist[0]['Caption'], tmplist[0]['FreeSpace']))
        result = delorder(path, logger, lowpath, accumfft_path)

    tmplist1 = get_fs_info()
    logger.info('删除一般文件后，%s盘剩余空间为：%.4fGB' % (tmplist1[0]['Caption'], tmplist1[0]['FreeSpace']))
    if tmplist1[0]['FreeSpace'] >= th:
        logger.info('磁盘内存充足，%s盘剩余空间为：%.4fGB，停止删除' % (tmplist1[0]['Caption'], tmplist1[0]['FreeSpace']))
        logger1.info('磁盘内存充足，%s盘剩余空间为：%.4fGB，停止删除' % (tmplist1[0]['Caption'], tmplist1[0]['FreeSpace']))
    else:
        ### 删除bakdata原始数据
        del_common_data_New(bakDataPath, [bakdatafilepathsList], bakData_thresh, '*.dat')

        tmplist2 = get_fs_info()
        logger.info('删除bakdata数据后，%s盘剩余空间为：%.4fGB' % (tmplist2[0]['Caption'], tmplist2[0]['FreeSpace']))
        if tmplist2[0]['FreeSpace'] >= th:
            logger.info('磁盘内存充足，%s盘剩余空间为：%.4fGB，停止删除' % (tmplist2[0]['Caption'], tmplist2[0]['FreeSpace']))
            logger1.info('磁盘内存充足，%s盘剩余空间为：%.4fGB，停止删除' % (tmplist2[0]['Caption'], tmplist2[0]['FreeSpace']))
        else:
            ### 删除lowdata数据
            del_common_data_New(path, lowdatapaths, lowdata_thresh, '*.bin')
            del_common_data_New(path, lowdatapaths, lowdata_thresh, '*.tmp_*')
            tmplist3 = get_fs_info()
            logger.info('删除lowdata数据后，%s盘剩余空间为：%.4fGB' % (tmplist3[0]['Caption'], tmplist3[0]['FreeSpace']))
            if tmplist3[0]['FreeSpace'] >= th:
                logger.info('磁盘内存充足，%s盘剩余空间为：%.4fGB，停止删除' % (tmplist3[0]['Caption'], tmplist3[0]['FreeSpace']))
                logger1.info('磁盘内存充足，%s盘剩余空间为：%.4fGB，停止删除' % (tmplist3[0]['Caption'], tmplist3[0]['FreeSpace']))
            else:
                print('无数据可删，%s盘剩余空间为：%.4fGB，停止删除' % (tmplist3[0]['Caption'], tmplist3[0]['FreeSpace']))
                logger.info('无数据可删，%s盘剩余空间为：%.4fGB，停止删除' % (tmplist3[0]['Caption'], tmplist3[0]['FreeSpace']))
                logger1.info('无数据可删，%s盘剩余空间为：%.4fGB，停止删除' % (tmplist3[0]['Caption'], tmplist3[0]['FreeSpace']))

    logger1.info('ending.......')
    logger.info('ending.......')
else:
    logger1.error('找不到磁盘%s' % disk)
    logger.error('找不到磁盘%s' % disk)

#
