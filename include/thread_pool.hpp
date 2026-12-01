#ifndef THREAD_POOL_HPP
#define THREAD_POOL_HPP

#include <vector>
#include <unordered_set>
#include <thread>
#include <queue>
#include <mutex>
#include <condition_variable>
#include <atomic>
#include "config.hpp"
#include "logger.hpp"
#include "client_connection.hpp"
#include <cstddef>

class ThreadPool
{
private:
    std::vector<std::thread> workers;
    std::queue<ClientConnection> client_queue;
    std::unordered_set<int> active_clients;
    std::mutex queue_mutex;
    std::condition_variable condition;
    bool stopping = false;
    void worker_job(std::size_t worker_id);
    ServerConfig config; // Store the server configuration
    Logger &logger; // Logger Refference
    std::atomic<bool> inject_worker_exception{false};

public:
    ThreadPool(std::size_t num_threads, const ServerConfig &config_param, Logger &logger_param, bool test_worker_exception = false);
    ~ThreadPool();
    bool enqueue_client(ClientConnection client_socket_fd);
    void shutdown();
};

#endif