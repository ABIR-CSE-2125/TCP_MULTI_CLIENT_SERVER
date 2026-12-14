
#include "thread_pool.hpp"
#include "communication.hpp"
#include "unique_socket.hpp"
#include "logger.hpp"
#include "active_client_guard.hpp"
#include "client_connection.hpp"
//===========================================================
#include <stdexcept>
#include <string>
#include <cerrno>
#include <cstring>
#include <sys/socket.h>
#include <mutex>

constexpr const char *OWNER = "THREAD_POOL";

namespace
{
    std::string connection_context(const ConnectionID &id, int fd)
    {
        return "ID=" + id +
               " | FD=" + std::to_string(fd);
    }

}

void ThreadPool::worker_job(std::size_t worker_id)
{
    const std::string worker_context =
        "[WORKER_" + std::to_string(worker_id) + "] ";

    while (true)
    {
        try
        {
            std::unique_lock<std::mutex> lock(queue_mutex);

            condition.wait(lock, [this]
                           { return stopping || !client_queue.empty(); });

            if (stopping && client_queue.empty())
            {
                return;
            }

            ClientConnection client_conn =
                std::move(client_queue.front());

            client_queue.pop();

            int client_fd = client_conn.socket.get();
            ConnectionID connection_id = client_conn.id;

            const std::string context = worker_context + connection_context(connection_id, client_fd);

            if (fault_hook)
            {
                fault_hook(WorkerCheckpoint::AFTER_DEQUEUE);
            }

            // Register client in active client set
            bool client_registered = false;

            try
            {
                auto result = active_clients.insert(client_fd);
                client_registered = result.second;
            }
            catch (const std::exception &e)
            {
                // Active client registration failed
                logger.log(
                    LogLevel::ERROR, OWNER,
                    context + " | Active client registration failed | Reason=" + e.what());
            }
            catch (...)
            {
                // Unknown registration failure
                logger.log(
                    LogLevel::ERROR, OWNER,
                    context + " | Active client registration failed | Reason=Unknown error");
            }

            if (!client_registered)
            {
                lock.unlock();

                // Client registration rejected
                logger.log(
                    LogLevel::WARN, OWNER,
                    context + " | Connection rejected | Reason=Active client registration failed");

                continue;
            }

            ActiveClientGuard active_client_guard(
                queue_mutex, active_clients, client_fd);

            lock.unlock();
            logger.log(
                LogLevel::DEBUG, OWNER,
                context + " | State=ACTIVE");

            if (fault_hook)
            {
                fault_hook(WorkerCheckpoint::AFTER_ACTIVE_REGISTRATION);
            }
            // Worker starts handling client

            // Handle client connection
            try
            {
                handle_client(client_fd, config, logger, OWNER, context);
            }
            catch (const std::exception &e)
            {
                // Connection handling exception
                logger.log(
                    LogLevel::WARN, OWNER,
                    context + " | Connection handling failed | Reason=" + e.what());
            }
            catch (...)
            {
                // Unknown connection handling exception
                logger.log(
                    LogLevel::WARN, OWNER,
                    context + " | Connection handling failed | Reason=Unknown error");
            }

            // Handler completed
            logger.log(
                LogLevel::INFO, OWNER,
                context + " | State=TERMINATED");
        }
        catch (const std::exception &e)
        {
            // Unexpected worker exception
            logger.log(
                LogLevel::ERROR, OWNER,
                std::string("ThreadPool | Unexpected worker thread error | Reason=") + e.what());

            return;
        }
        catch (...)
        {
            // Unknown worker exception
            logger.log(
                LogLevel::ERROR, OWNER,
                "ThreadPool | Unexpected worker thread error | Reason=Unknown error");

            return;
        }
    }
}

ThreadPool::ThreadPool(
    std::size_t num_threads,
    const ServerConfig &config_param,
    Logger &logger_param,
    IClientQueue &client_queue,
    WorkerFaultHook fault_hook_param)
    : client_queue(client_queue),
      config(config_param),
      logger(logger_param),
      fault_hook(fault_hook_param)
{
    if (num_threads < 1)
    {
        throw std::invalid_argument(
            "Thread pool must have at least one worker");
    }

    for (std::size_t i = 0; i < num_threads; ++i)
    {
        try
        {
            workers.emplace_back(&ThreadPool::worker_job, this, i);
        }
        catch (...)
        {
            {
                std::lock_guard<std::mutex> lock(queue_mutex);
                stopping = true;
            }

            condition.notify_all();

            for (std::thread &worker : workers)
            {
                if (worker.joinable())
                {
                    worker.join();
                }
            }

            throw;
        }
    }
}

bool ThreadPool::enqueue_client(ClientConnection client_conn)
{
    bool queue_full = false;
    bool pool_stopping = false;
    int client_fd = client_conn.socket.get();
    ConnectionID connection_id = client_conn.id;

    const std::string context =
        connection_context(connection_id, client_fd);
    {
        std::lock_guard<std::mutex> lock(queue_mutex);

        if (stopping)
        {
            pool_stopping = true;
        }
        else if (client_queue.size() >= config.max_pending_clients)
        {
            queue_full = true;
        }
        else
        {
            bool inserted = false;
            try
            {
                if (fault_hook)
                    fault_hook(WorkerCheckpoint::BEFORE_QUEUE_INSERTION);

                client_queue.push(std::move(client_conn));
                inserted = true;
                // throw std::runtime_error("Injected exception in enqueue_client");
                if (fault_hook)
                    fault_hook(WorkerCheckpoint::AFTER_QUEUE_INSERTION);
            }

            catch (const std::exception &e)
            {
                if (!inserted)
                {
                    logger.log(
                        LogLevel::ERROR,
                        OWNER,
                        context + " | Queue insertion failed | Reason=" + e.what());
                    return false;
                }
                else
                {
                    logger.log(
                        LogLevel::ERROR,
                        OWNER,
                        context + " | Post-insertion exception | Reason=" + e.what());
                }
            }
            catch (...)
            {
                if (!inserted)
                {
                    logger.log(
                        LogLevel::ERROR,
                        OWNER,
                        context + " | Queue insertion failed | Reason=Unknown error");
                    return false;
                }
                else
                {
                    logger.log(
                        LogLevel::ERROR,
                        OWNER,
                        context + " | Post-insertion exception | Reason=Unknown error");
                }
            }
            logger.log(
                LogLevel::DEBUG,
                OWNER,
                "Client queued | Pending clients=" +
                    std::to_string(client_queue.size()) +
                    " | Configured capacity=" +
                    std::to_string(config.max_pending_clients));
        }
    }

    if (pool_stopping)
    {
        const char response = 0x02;

        send_all(
            client_fd,
            &response,
            sizeof(response),
            logger,
            OWNER,
            context);

        logger.log(
            LogLevel::WARN,
            OWNER,
            context + " | Connection rejected | Reason=Thread pool is stopping");

        return false;
    }
    if (queue_full)
    {
        const char response = 0x01;

        send_all(
            client_fd,
            &response,
            sizeof(response),
            logger,
            OWNER,
            context);

        logger.log(
            LogLevel::WARN,
            OWNER,
            context + " | Connection rejected | Reason=Pending queue full");

        return false;
    }

    condition.notify_one();
    const char response = 0x00;
    send_all(
        client_fd,
        &response,
        sizeof(response),
        logger,
        OWNER,
        context);
    // Successfully queued
    logger.log(
        LogLevel::DEBUG, OWNER,
        context + " | State=QUEUED");

    return true;
}

void ThreadPool::shutdown()
{
    {
        std::lock_guard<std::mutex> lock(queue_mutex);

        stopping = true;

        logger.log(
            LogLevel::INFO, OWNER,
            "===================== Shutdown Initiated =====================");

        logger.log(
            LogLevel::INFO, OWNER,
            "Cleaning up " + std::to_string(client_queue.size()) +
                " pending client(s)");

        while (!client_queue.empty())
        {
            client_queue.pop();
        }

        logger.log(
            LogLevel::INFO, OWNER,
            "Pending client cleanup completed");

        logger.log(
            LogLevel::INFO, OWNER,
            "Cleaning up " + std::to_string(active_clients.size()) +
                " active client(s)");

        int successful_shutdowns = 0;
        int failed_shutdowns = 0;

        for (int client_socket_fd : active_clients)
        {
            if (::shutdown(client_socket_fd, SHUT_RDWR) == 0)
            {
                ++successful_shutdowns;
            }
            else
            {
                int error_code = errno;
                ++failed_shutdowns;

                logger.log(
                    LogLevel::WARN, OWNER,
                    "Failed to signal shutdown for client FD " +
                        std::to_string(client_socket_fd) + ": " +
                        strerror(error_code));
            }
        }

        logger.log(
            LogLevel::INFO, OWNER,
            "Active client shutdown signals: " +
                std::to_string(successful_shutdowns) + " successful, " +
                std::to_string(failed_shutdowns) + " failed");
    }

    condition.notify_all();

    logger.log(
        LogLevel::INFO, OWNER,
        "Waiting for worker threads to terminate");

    for (std::thread &worker : workers)
    {
        if (worker.joinable())
        {
            worker.join();
        }
    }

    logger.log(
        LogLevel::INFO, OWNER,
        "All worker threads terminated. Shutdown successful");
}

ThreadPool::~ThreadPool()
{
    shutdown();
}
