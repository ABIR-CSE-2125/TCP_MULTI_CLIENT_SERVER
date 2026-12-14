#ifndef THREAD_POOL_HPP
#define THREAD_POOL_HPP

#include <vector>
#include <unordered_set>
#include <thread>
#include <queue>
#include <mutex>
#include <condition_variable>
#include <cstddef>
#include "config.hpp"
#include "logger.hpp"
#include "client_connection.hpp"
#include "i_client_queue.hpp"

enum class WorkerCheckpoint
{
    AFTER_DEQUEUE,
    AFTER_ACTIVE_REGISTRATION,
    BEFORE_QUEUE_INSERTION,
    AFTER_QUEUE_INSERTION
};

using WorkerFaultHook = void (*)(WorkerCheckpoint);

class ThreadPool
{
private:
    std::vector<std::thread> workers;
    IClientQueue &client_queue;
    std::unordered_set<int> active_clients;
    std::mutex queue_mutex;
    std::condition_variable condition;
    bool stopping = false;
    void worker_job(std::size_t worker_id);
    ServerConfig config; // Store the server configuration
    Logger &logger;      // Logger Refference
    WorkerFaultHook fault_hook;

public:
    ThreadPool(std::size_t num_threads, const ServerConfig &config_param, Logger &logger_param, IClientQueue &queue, WorkerFaultHook fault_hook = nullptr);
    ~ThreadPool();
    bool enqueue_client(ClientConnection client_socket_fd);
    void shutdown();
};
#endif